import hashlib
import io
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from scientific_project_context import cli as spctx_cli  # noqa: E402
from scientific_project_context import health  # noqa: E402
from scientific_project_context import project  # noqa: E402
from scientific_project_context.project import (  # noqa: E402
    AGENT_SKILL_PATHS,
    SKILL_TRIGGER_SEPARATOR,
    apply_index_sync,
    plan_index_sync,
    plan_initialization,
)
from scientific_project_context.resources import (  # noqa: E402
    ResourceCatalog,
    ResourceEntry,
    calculate_bundle_sha256,
    load_filesystem_resources,
)


FILESYSTEM_CATALOG = load_filesystem_resources(ROOT / "template")
INDEX = ".context/index.md"


def index_entry(path: str) -> str:
    target = path.removeprefix(".context/")
    return f"- [{target}]({target})\n"


def hand_index(*lines: str) -> str:
    return (
        "# Context Index\n\n"
        f"{health.CONTEXT_INVENTORY_BEGIN}\n"
        + "".join(lines)
        + f"{health.CONTEXT_INVENTORY_END}\n"
    )


def write_fixture_file(root: Path, relative: str, content: str = "# Fixture\n") -> None:
    path = root / relative
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")


def project_findings(root: Path) -> tuple[health.Finding, ...]:
    return health.check_project(FILESYSTEM_CATALOG, root).findings


class CLIContractTests(unittest.TestCase):
    def test_template_resource_contract_passes(self) -> None:
        result = health.check_template_resources(FILESYSTEM_CATALOG)

        self.assertEqual(health.TEMPLATE_RESOURCE_TARGET, result.target)
        self.assertEqual(FILESYSTEM_CATALOG.bundle_sha256, result.resource_bundle_sha256)
        self.assertEqual((), result.findings)

    def test_broken_json_contract_still_exits_zero(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            output = io.StringIO()

            result = spctx_cli.main(
                ["check", tmp, "--json"],
                catalog=FILESYSTEM_CATALOG,
                stdout=output,
            )

            payload = json.loads(output.getvalue())
            self.assertEqual(0, result)
            self.assertNotIn("result", payload)
            self.assertGreater(len(payload["findings"]), 0)
            self.assertEqual("DH-REQ-001", payload["findings"][0]["check_id"])
            self.assertEqual(health.BROKEN, payload["findings"][0]["severity"])

    def test_actual_repository_uses_the_same_lifecycle_and_index_contract(self) -> None:
        findings = project_findings(ROOT)
        index_plan = plan_index_sync(FILESYSTEM_CATALOG, ROOT)

        self.assertEqual((), findings)
        self.assertEqual("no_changes", index_plan.action)
        self.assertEqual(
            health.discover_specialized_owners(ROOT).owners,
            index_plan.specialized_owners,
        )
        for relative in AGENT_SKILL_PATHS:
            self.assertEqual(
                (ROOT / "template" / relative).read_bytes(),
                (ROOT / relative).read_bytes(),
            )

        retrofit_plan = plan_initialization(
            FILESYSTEM_CATALOG,
            ROOT,
            "retrofit",
        )

        self.assertEqual((), retrofit_plan.copy_files)
        self.assertEqual(
            {"AGENTS.md", ".context/project.md", ".context/scientific-practice.md"},
            set(retrofit_plan.retained_files),
        )
        self.assertEqual(
            {*AGENT_SKILL_PATHS, INDEX}, set(retrofit_plan.identical_files)
        )
        self.assertEqual((), retrofit_plan.conflicts)


    def test_show_prints_packaged_text_and_lists_what_it_can_show(self) -> None:
        packaged = FILESYSTEM_CATALOG.get("template/AGENTS.md").content.decode("utf-8")
        for requested in ("AGENTS.md", "./AGENTS.md"):
            output = io.StringIO()
            self.assertEqual(0, spctx_cli.main(["show", requested], catalog=FILESYSTEM_CATALOG, stdout=output))
            self.assertEqual(packaged, output.getvalue())

        skill = ".agents/skills/spctx-literature/SKILL.md"
        output = io.StringIO()
        spctx_cli.main(["show", skill.replace("/", "\\")], catalog=FILESYSTEM_CATALOG, stdout=output)
        self.assertEqual(FILESYSTEM_CATALOG.get(f"template/{skill}").content.decode("utf-8"), output.getvalue())

        output = io.StringIO()
        self.assertEqual(0, spctx_cli.main(["show"], catalog=FILESYSTEM_CATALOG, stdout=output))
        listed = output.getvalue().splitlines()
        self.assertEqual(8, len(listed))
        self.assertIn(".context/scientific-practice.md", listed)

        output, errors = io.StringIO(), io.StringIO()
        code = spctx_cli.main(
            ["show", "README.md"], catalog=FILESYSTEM_CATALOG, stdout=output, stderr=errors
        )
        self.assertEqual(2, code)
        self.assertEqual("", output.getvalue())
        self.assertIn("README.md is not a packaged file", errors.getvalue())
        self.assertIn("  AGENTS.md\n", errors.getvalue())


class PackageStampTests(unittest.TestCase):
    def test_only_a_later_version_counts_as_newer(self) -> None:
        for stamp, newer in (
            ("0.1.0.dev30", True),
            ("0.1.0.dev100", True),
            ("0.1.0", True),
            ("0.2.0.dev1", True),
            ("1.0", True),
            ("0.1.0.dev29", False),
            ("0.1.0.dev28", False),
            ("0.1.0rc1", False),
            ("garbage", False),
        ):
            with self.subTest(stamp=stamp):
                text = f"Body.\n<!-- spctx {stamp} -->\n"
                self.assertEqual(stamp if newer else None, project.newer_package_stamp(text))
        self.assertIsNone(project.newer_package_stamp("Mentions `<!-- spctx 0.9.0 -->` in prose.\n"))

    def test_text_without_its_stamp_matches_the_unstamped_earlier_text(self) -> None:
        earlier = "Line one.\n\nLine two.\n"
        self.assertEqual(earlier, project.without_package_stamp(earlier))
        self.assertEqual(
            earlier.strip(),
            project.without_package_stamp(f"Line one.\n\nLine two.\n\n{project.PACKAGE_STAMP}\n"),
        )

    def test_yaml_problems_are_named_and_quoted_values_pass(self) -> None:
        for description, problem in (
            ('Use for X. Also use for requests such as: "a".', "colon followed by a space"),
            ('Use for X. Also use for requests such as "a: b".', "colon followed by a space"),
            ("Use for X # not a comment.", "starts a YAML comment"),
            ("Use for X such as:", "colon at the end"),
            ("- a list item", 'starts with "-"'),
            ("[bracketed]", 'starts with "["'),
        ):
            with self.subTest(description=description):
                self.assertIn(problem, project.description_yaml_problem(description))
        for description in (
            '"Quoted: anything goes"',
            'Use for X. Also use for requests such as "a", "b".',
            "Ratios like 1:2 and URLs like https://example.org pass.",
        ):
            with self.subTest(description=description):
                self.assertIsNone(project.description_yaml_problem(description))

    def test_the_earlier_separator_loses_its_colon_once(self) -> None:
        expected = f'{SKILL_TRIGGER_SEPARATOR} "refit the decay model".'
        for phrasings in (
            'Also use for requests such as: "refit the decay model".',
            'Also use for requests such as:"refit the decay model".',
            'Also use for requests such as:\t"refit the decay model".',
            expected,
        ):
            with self.subTest(phrasings=phrasings):
                once = project.normalize_trigger_phrasings(phrasings)
                self.assertEqual(expected, once)
                self.assertEqual(once, project.normalize_trigger_phrasings(once))


class LifecycleLayoutTests(unittest.TestCase):
    def create_lifecycle_layout(self, root: Path) -> None:
        write_fixture_file(
            root,
            "AGENTS.md",
            (ROOT / "template/AGENTS.md").read_text(encoding="utf-8"),
        )
        write_fixture_file(
            root,
            ".context/scientific-practice.md",
            (ROOT / "template/.context/scientific-practice.md").read_text(
                encoding="utf-8"
            ),
        )
        write_fixture_file(
            root,
            ".context/project.md",
            "# Project Context\n\n"
            "Purpose: keep compact current fixture context.\n"
            "Read when: changing or checking the fixture.\n"
            "Update when: fixture context changes.\n",
        )
        for relative in AGENT_SKILL_PATHS:
            write_fixture_file(
                root,
                relative,
                (ROOT / "template" / relative).read_text(encoding="utf-8"),
            )
        write_fixture_file(
            root,
            INDEX,
            (ROOT / "template" / INDEX).read_text(encoding="utf-8"),
        )

    def sync_index(self, root: Path) -> None:
        apply_index_sync(plan_index_sync(FILESYSTEM_CATALOG, root))

    def test_a_fresh_layout_has_a_current_empty_index(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self.create_lifecycle_layout(root)

            findings: list[health.Finding] = []
            health.check_context_index_pressure(root, findings)

            self.assertEqual([], findings)

    def test_malformed_required_agent_skill_is_a_blocker(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self.create_lifecycle_layout(root)
            write_fixture_file(
                root,
                ".agents/skills/spctx-project-context/SKILL.md",
                "# Missing YAML frontmatter\n",
            )

            findings = project_findings(root)
            skill_findings = [
                finding for finding in findings if finding.check_id == "DH-SKILL-001"
            ]

            self.assertEqual(1, len(skill_findings))
            self.assertEqual(health.BROKEN, skill_findings[0].severity)
            self.assertEqual(
                ".agents/skills/spctx-project-context/SKILL.md",
                skill_findings[0].path,
            )

    SKILL_RELATIVE = ".agents/skills/spctx-project-context/SKILL.md"
    CLAUDE_POINTER_RELATIVE = ".claude/skills/spctx-project-context/SKILL.md"

    def test_claude_pointer_that_matches_its_skill_is_not_reported(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self.create_lifecycle_layout(root)
            description = project.parse_agent_skill_content(
                (root / self.SKILL_RELATIVE).read_bytes()
            ).description
            write_fixture_file(
                root,
                self.CLAUDE_POINTER_RELATIVE,
                project.build_claude_skill_stub(
                    "spctx-project-context", description
                ).decode("utf-8"),
            )

            self.assertEqual(
                [],
                [
                    finding
                    for finding in project_findings(root)
                    if finding.check_id == "DH-SKILL-004"
                ],
            )

    def test_claude_pointer_that_lost_its_skills_triggers_is_reported(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self.create_lifecycle_layout(root)
            write_fixture_file(
                root,
                self.CLAUDE_POINTER_RELATIVE,
                project.build_claude_skill_stub(
                    "spctx-project-context", "Some other description."
                ).decode("utf-8"),
            )

            pointer_findings = [
                finding
                for finding in project_findings(root)
                if finding.check_id == "DH-SKILL-004"
            ]

            self.assertEqual(1, len(pointer_findings))
            self.assertEqual(health.UNFINISHED, pointer_findings[0].severity)
            self.assertEqual("description", pointer_findings[0].evidence)

    def write_tuned_skill(
        self,
        root: Path,
        *,
        description_suffix: str = "",
        replacement_description: str | None = None,
        body_suffix: str = "",
    ) -> None:
        lines = (
            (ROOT / "template" / self.SKILL_RELATIVE)
            .read_text(encoding="utf-8")
            .splitlines()
        )
        for index, line in enumerate(lines):
            if line.startswith("description: "):
                lines[index] = (
                    f"description: {replacement_description}"
                    if replacement_description is not None
                    else line + description_suffix
                )
                break
        text = "\n".join(lines) + "\n" + body_suffix
        write_fixture_file(root, self.SKILL_RELATIVE, text)

    def skill_drift_findings(self, root: Path, check_id: str) -> list[health.Finding]:
        return [
            finding for finding in project_findings(root) if finding.check_id == check_id
        ]

    def test_project_triggers_after_the_separator_are_not_reported(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self.create_lifecycle_layout(root)
            self.write_tuned_skill(
                root,
                description_suffix=(
                    f' {SKILL_TRIGGER_SEPARATOR} "exclude these samples", '
                    '"refit the decay model".'
                ),
            )

            self.assertEqual([], self.skill_drift_findings(root, "DH-SKILL-002"))

    def test_rewritten_description_is_reported_as_informational(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self.create_lifecycle_layout(root)
            self.write_tuned_skill(
                root,
                replacement_description=(
                    'Use for requests such as "refresh the project context".'
                ),
            )

            findings = self.skill_drift_findings(root, "DH-SKILL-002")

            self.assertEqual(1, len(findings))
            self.assertEqual(health.NOTED, findings[0].severity)
            self.assertEqual(self.SKILL_RELATIVE, findings[0].path)

    def test_appending_triggers_without_the_separator_is_reported(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self.create_lifecycle_layout(root)
            self.write_tuned_skill(root, description_suffix=' Say "exclude these samples".')

            findings = self.skill_drift_findings(root, "DH-SKILL-002")

            self.assertEqual(
                ["description: extended_without_separator"],
                [finding.evidence for finding in findings],
            )

    def test_modified_skill_body_is_reported_as_informational(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self.create_lifecycle_layout(root)
            self.write_tuned_skill(root, body_suffix="\n## Project Step\n\nRun the pipeline.\n")

            findings = self.skill_drift_findings(root, "DH-SKILL-003")

            self.assertEqual(1, len(findings))
            self.assertEqual(health.NOTED, findings[0].severity)
            # An upgrade follows this skill's own steps, so an old copy runs an old upgrade.
            self.assertIn("before upgrading", findings[0].next_action)

    def test_untouched_packaged_skills_report_no_drift(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self.create_lifecycle_layout(root)

            drift = [
                finding
                for finding in project_findings(root)
                if finding.check_id in {"DH-SKILL-002", "DH-SKILL-003"}
            ]

            self.assertEqual([], drift)

    def test_diff_shows_only_regions_that_differ_from_the_packaged_version(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self.create_lifecycle_layout(root)

            self.assertEqual((), health.diff_managed_regions(FILESYSTEM_CATALOG, root))

            self.write_tuned_skill(
                root,
                description_suffix=f' {SKILL_TRIGGER_SEPARATOR} "exclude these samples".',
            )
            differences = health.diff_managed_regions(FILESYSTEM_CATALOG, root)

            self.assertEqual(1, len(differences))
            self.assertEqual("description", differences[0].region)
            self.assertEqual("extended", differences[0].state)
            self.assertIn("exclude these samples", differences[0].diff)

    def test_tuning_state_separates_project_phrasings_from_divergence(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self.create_lifecycle_layout(root)

            states = {
                entry.path: entry.state
                for entry in health.inspect_skill_tuning(FILESYSTEM_CATALOG, root)
            }
            self.assertEqual({"untuned"}, set(states.values()))
            self.assertEqual(len(health.AGENT_SKILLS), len(states))

            self.write_tuned_skill(
                root,
                description_suffix=f' {SKILL_TRIGGER_SEPARATOR} "exclude these samples".',
            )
            tuned = {
                entry.path: entry.state
                for entry in health.inspect_skill_tuning(FILESYSTEM_CATALOG, root)
            }
            self.assertEqual("tuned", tuned[self.SKILL_RELATIVE])

            self.write_tuned_skill(root, replacement_description="Rewritten.")
            diverged = {
                entry.path: entry.state
                for entry in health.inspect_skill_tuning(FILESYSTEM_CATALOG, root)
            }
            self.assertEqual("diverged", diverged[self.SKILL_RELATIVE])

    def test_repeating_packaged_skill_text_is_a_finding(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self.create_lifecycle_layout(root)
            echoed = (
                "Classify what you find as observed, proposed interpretation, or unknown. "
                "A filename does not establish scientific meaning or who may change something."
            )
            agents = root / "AGENTS.md"
            agents.write_text(
                agents.read_text(encoding="utf-8") + f"\n## Local Rule\n\n{echoed}\n",
                encoding="utf-8",
            )

            echoes = [
                finding
                for finding in project_findings(root)
                if finding.check_id == "DH-DUP-001"
            ]

            self.assertEqual(1, len(echoes))
            self.assertEqual("AGENTS.md", echoes[0].path)
            self.assertIn("packaged", echoes[0].message)

    def test_duplication_among_project_files_is_pressure_not_a_finding(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self.create_lifecycle_layout(root)
            passage = (
                "Every excluded recording needs a specific recorded reason that a "
                "reviewer can check against the acquisition notes later.\n"
            )
            write_fixture_file(
                root,
                ".context/curation.md",
                "# Curation\n\nPurpose: own curation.\nRead when: curating.\n"
                f"Update when: curation changes.\n\n{passage}",
            )
            write_fixture_file(
                root,
                ".context/task-board.md",
                "# Tasks\n\nPurpose: track work.\nRead when: planning.\n"
                f"Update when: work changes.\n\n{passage}",
            )

            result = health.check_project(FILESYSTEM_CATALOG, root)
            repeated = [
                passage
                for passage in result.repeated_passages
                if passage.kind == "project"
            ]

            self.assertEqual(1, len(repeated))
            self.assertIn("specific recorded reason", repeated[0].passage)
            self.assertEqual(
                [],
                [
                    finding
                    for finding in result.findings
                    if finding.check_id == "DH-DUP-001"
                ],
            )

    def test_generated_inventory_and_code_blocks_do_not_count_as_duplication(
        self,
    ) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self.create_lifecycle_layout(root)
            shared_command = (
                "```\nspctx check . --diff and then rerun the whole pipeline "
                "from the repository root every single time\n```\n"
            )
            write_fixture_file(
                root,
                ".context/curation.md",
                "# Curation\n\nPurpose: own curation.\nRead when: curating.\n"
                f"Update when: curation changes.\n\n{shared_command}",
            )
            write_fixture_file(
                root,
                ".context/task-board.md",
                "# Tasks\n\nPurpose: track work.\nRead when: planning.\n"
                f"Update when: work changes.\n\n{shared_command}",
            )

            duplication = [
                finding
                for finding in project_findings(root)
                if finding.check_id == "DH-DUP-001"
            ]

            self.assertEqual([], duplication)

    def test_documents_added_after_the_index_are_reported_missing_from_it(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self.create_lifecycle_layout(root)
            write_fixture_file(root, ".context/task-board.md")
            write_fixture_file(root, ".context/methods/pipeline-overview.md")

            findings: list[health.Finding] = []
            health.check_context_index_pressure(root, findings)

            self.assertEqual(["DH-ROUTE-002"], [finding.check_id for finding in findings])
            self.assertEqual(health.UNFINISHED, findings[0].severity)
            self.assertIn(
                "missing: .context/methods/pipeline-overview.md, .context/task-board.md",
                findings[0].evidence,
            )

    def test_a_single_document_is_listed_too(self) -> None:
        """The index is the one list of context documents, from the first one on."""

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self.create_lifecycle_layout(root)
            write_fixture_file(
                root,
                ".context/task-board.md",
                "# Tasks\n\nPurpose: track work.\nRead when: planning.\nUpdate when: work changes.\n",
            )

            findings: list[health.Finding] = []
            health.check_context_index_pressure(root, findings)
            self.assertEqual(["DH-ROUTE-002"], [finding.check_id for finding in findings])

            self.sync_index(root)
            self.assertEqual((), project_findings(root))

    def test_generated_context_inventory_is_parsed_and_checked(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self.create_lifecycle_layout(root)
            owner = ".context/active/method-validation.md"
            write_fixture_file(root, owner)
            write_fixture_file(root, INDEX, hand_index(index_entry(owner)))

            findings: list[health.Finding] = []
            active = health.parse_context_index(root, findings)

            self.assertEqual([owner], active)
            self.assertEqual([], findings)

    def test_generated_context_index_requires_exact_marker_pair(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self.create_lifecycle_layout(root)
            write_fixture_file(
                root,
                INDEX,
                f"# Context Index\n\n{health.CONTEXT_INVENTORY_BEGIN}\n",
            )

            findings: list[health.Finding] = []
            health.parse_context_index(root, findings)

            self.assertEqual(["DH-ROUTE-001"], [finding.check_id for finding in findings])
            self.assertEqual(health.BROKEN, findings[0].severity)

    def test_an_index_without_a_generated_list_is_broken(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self.create_lifecycle_layout(root)
            write_fixture_file(
                root,
                INDEX,
                "# Context Index\n\n"
                "- [project.md](project.md)\n"
                "- [method-validation.md](method-validation.md)\n",
            )

            findings: list[health.Finding] = []
            active = health.parse_context_index(root, findings)

            self.assertEqual([], active)
            self.assertEqual(["DH-ROUTE-001"], [finding.check_id for finding in findings])
            self.assertEqual(health.BROKEN, findings[0].severity)
            self.assertIn("no valid generated list", findings[0].message)

    def test_text_around_the_generated_list_is_reported(self) -> None:
        """A hand-kept list beside the generated one is the drift this index exists to stop."""

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self.create_lifecycle_layout(root)
            index = root / INDEX
            index.write_text(
                index.read_text(encoding="utf-8") + "\n- [Methods](methods.md): the method.\n",
                encoding="utf-8",
            )

            findings = project_findings(root)

            self.assertEqual(["DH-ROUTE-006"], [finding.check_id for finding in findings])
            differences = health.diff_managed_regions(FILESYSTEM_CATALOG, root)
            self.assertEqual(["heading"], [difference.region for difference in differences])
            self.assertIn("+- [Methods](methods.md)", differences[0].diff)

    def test_an_index_heading_from_an_earlier_package_is_stale_not_foreign(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self.create_lifecycle_layout(root)
            packaged = (ROOT / "template" / INDEX).read_text(encoding="utf-8")
            earlier = packaged.replace(
                "Purpose: list every context document", "Purpose: list each context document"
            )
            write_fixture_file(root, INDEX, earlier)
            digest = hashlib.sha256(
                project.context_index_frame(earlier).encode("utf-8")
            ).hexdigest()

            with mock.patch.object(project, "EARLIER_CONTEXT_INDEX_FRAMES", frozenset({digest})):
                findings = project_findings(root)
                self.assertEqual(["DH-ROUTE-002"], [finding.check_id for finding in findings])

                self.sync_index(root)
                self.assertEqual(
                    packaged.encode("utf-8"),
                    (root / INDEX).read_bytes().replace(b"\r\n", b"\n"),
                )
                self.assertEqual((), project_findings(root))

    def test_a_readme_at_the_context_root_is_reported_and_never_listed(self) -> None:
        """It would compete with `project.md` as the place to start."""

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self.create_lifecycle_layout(root)
            write_fixture_file(root, ".context/README.md", "# Start here\n")

            findings = project_findings(root)

            self.assertEqual(["DH-ROUTE-007"], [finding.check_id for finding in findings])
            self.assertNotIn(
                ".context/README.md", health.discover_specialized_owners(root).owners
            )

    def test_generated_context_index_rejects_noncanonical_inventory_content(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self.create_lifecycle_layout(root)
            write_fixture_file(root, ".context/task-board.md")
            write_fixture_file(
                root,
                INDEX,
                hand_index(
                    index_entry(".context/task-board.md"),
                    "Hand-written note inside the generated block.\n",
                ),
            )

            findings: list[health.Finding] = []
            health.parse_context_index(root, findings)

            self.assertEqual(["DH-ROUTE-001"], [finding.check_id for finding in findings])
            self.assertIn("edited by hand", findings[0].message)

    def test_generated_context_index_rejects_unsafe_paths_without_dereferencing_them(self) -> None:
        cases = (
            "../outside.md",
            "/absolute/outside.md",
            "C:/outside.md",
            "active/../task-board.md",
            "active\\owner.md",
            "active",
        )
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            for index, unsafe in enumerate(cases):
                with self.subTest(path=unsafe):
                    root = base / str(index)
                    self.create_lifecycle_layout(root)
                    write_fixture_file(root, INDEX, hand_index(f"- [{unsafe}]({unsafe})\n"))

                    findings = project_findings(root)

                    self.assertIn("DH-ROUTE-001", [finding.check_id for finding in findings])
                    self.assertTrue(
                        any("unsafe or non-canonical" in finding.message for finding in findings)
                    )

    def test_symlinked_custom_owner_blocks_before_inventory_file_checks(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self.create_lifecycle_layout(root)
            outside = root / "outside.md"
            outside.write_text("# Outside\n", encoding="utf-8")
            owner = root / ".context" / "active" / "linked-owner.md"
            owner.parent.mkdir(parents=True)
            try:
                owner.symlink_to(outside)
            except OSError as exc:
                self.skipTest(f"symlink creation is unavailable: {exc}")
            write_fixture_file(
                root, INDEX, hand_index(index_entry(".context/active/linked-owner.md"))
            )

            findings = project_findings(root)

            self.assertIn("DH-ROUTE-003", [finding.check_id for finding in findings])

    def test_generated_inventory_must_exactly_match_owner_discovery(self) -> None:
        cases = {
            "missing": (
                [".context/task-board.md", ".context/active/data-dictionary.md"],
                [".context/task-board.md"],
                "missing:",
            ),
            "extra": (
                [".context/task-board.md"],
                [".context/task-board.md", ".context/notes.md"],
                "extra:",
            ),
            "duplicate": (
                [".context/task-board.md"],
                [".context/task-board.md", ".context/task-board.md"],
                "duplicates:",
            ),
            "order": (
                [".context/task-board.md", ".context/roadmap.md"],
                [".context/task-board.md", ".context/roadmap.md"],
                "deterministic order",
            ),
        }

        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            for name, (owners, inventory, evidence) in cases.items():
                with self.subTest(name=name):
                    root = base / name
                    self.create_lifecycle_layout(root)
                    for owner in owners:
                        write_fixture_file(root, owner)
                    expected = health.discover_specialized_owners(root).owners
                    if name == "order":
                        inventory = list(reversed(expected))
                    write_fixture_file(
                        root, INDEX, hand_index(*(index_entry(path) for path in inventory))
                    )

                    findings: list[health.Finding] = []
                    health.check_context_index_pressure(root, findings)

                    self.assertEqual(["DH-ROUTE-002"], [finding.check_id for finding in findings])
                    self.assertIn(evidence, findings[0].evidence)

    def test_generated_inventory_matching_discovery_is_clean(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self.create_lifecycle_layout(root)
            write_fixture_file(root, ".context/task-board.md")
            write_fixture_file(root, ".context/active/data-dictionary.md")
            owners = health.discover_specialized_owners(root).owners
            write_fixture_file(root, INDEX, hand_index(*(index_entry(path) for path in owners)))

            findings: list[health.Finding] = []
            health.check_context_index_pressure(root, findings)

            self.assertEqual([], findings)

    def test_project_named_direct_context_is_discovered_without_a_kind_registry(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self.create_lifecycle_layout(root)
            custom = ".context/experiment-notes.md"
            write_fixture_file(
                root,
                custom,
                "# Experiment Notes\n\n"
                "Purpose: retain current experiment interpretation.\n"
                "Read when: changing or interpreting the experiment.\n"
                "Update when: inputs, interpretation, or evidence changes.\n",
            )

            discovery = health.discover_specialized_owners(root)

            self.assertFalse(discovery.conflicts)
            self.assertIn(custom, discovery.owners)

    def test_context_guidance_warns_without_rewriting_project_meaning(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self.create_lifecycle_layout(root)
            custom = ".context/active/custom-method.md"
            write_fixture_file(
                root,
                custom,
                "# Custom Method\n\nPurpose: own the current custom method.\n",
            )
            findings: list[health.Finding] = []

            health.check_context_guidance(root, findings)

            self.assertEqual(["DH-GUIDE-001"], [finding.check_id for finding in findings])
            self.assertEqual(custom, findings[0].path)
            self.assertIn("read when", findings[0].evidence)
            self.assertIn("update when", findings[0].evidence)

    def test_context_index_lists_every_document_from_the_first(self) -> None:
        paths = (".context/decision-register.md", ".context/methods/method-validation.md")
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            for count in range(3):
                with self.subTest(count=count):
                    root = base / f"owner-count-{count}"
                    self.create_lifecycle_layout(root)
                    for path in paths[:count]:
                        write_fixture_file(root, path)

                    findings: list[health.Finding] = []
                    health.check_context_index_pressure(root, findings)

                    self.assertEqual(
                        ["DH-ROUTE-002"] if count else [],
                        [finding.check_id for finding in findings],
                    )

    def test_unsafe_owner_structure_blocks_health_and_index_consistently(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self.create_lifecycle_layout(root)
            outside = root / "outside"
            outside.mkdir()
            try:
                (root / ".context" / "linked").symlink_to(outside, target_is_directory=True)
            except OSError as exc:
                self.skipTest(f"directory symlink creation is unavailable: {exc}")

            findings: list[health.Finding] = []
            health.check_context_index_pressure(root, findings)
            plan = plan_index_sync(FILESYSTEM_CATALOG, root)

            self.assertEqual(["DH-ROUTE-003"], [finding.check_id for finding in findings])
            self.assertEqual(health.BROKEN, findings[0].severity)
            self.assertEqual("blocked", plan.action)
            self.assertEqual(plan.conflicts, health.discover_specialized_owners(root).conflicts)

    def test_symlinked_context_index_is_a_health_blocker(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self.create_lifecycle_layout(root)
            write_fixture_file(root, ".context/task-board.md")
            real_index = root / "index-target.md"
            real_index.write_text(
                hand_index(index_entry(".context/task-board.md")), encoding="utf-8"
            )
            context_index = root / INDEX
            context_index.unlink()
            try:
                context_index.symlink_to(real_index)
            except OSError as exc:
                self.skipTest(f"symlink creation is unavailable: {exc}")

            findings = project_findings(root)

            index_findings = [finding for finding in findings if finding.check_id == "DH-ROUTE-003"]
            self.assertEqual(1, len(index_findings))
            self.assertEqual(health.BROKEN, index_findings[0].severity)
            self.assertEqual(INDEX, index_findings[0].path)

    def test_non_owner_design_symlink_blocks_before_recursive_checks(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self.create_lifecycle_layout(root)
            outside = root / "outside.md"
            outside.write_text("# Outside\n", encoding="utf-8")
            linked = root / ".context" / "notes" / "linked.md"
            linked.parent.mkdir()
            try:
                linked.symlink_to(outside)
            except OSError as exc:
                self.skipTest(f"symlink creation is unavailable: {exc}")

            findings = project_findings(root)

            self.assertEqual(["DH-ROUTE-003"], [finding.check_id for finding in findings])
            self.assertEqual(".context/notes/linked.md", findings[0].path)

    def test_required_file_directory_is_reported_without_reading_it(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self.create_lifecycle_layout(root)
            project = root / ".context" / "project.md"
            project.unlink()
            project.mkdir()

            findings = project_findings(root)

            self.assertEqual(["DH-REQ-001"], [finding.check_id for finding in findings])
            self.assertEqual(".context/project.md", findings[0].path)

    def test_populated_lifecycle_with_specialized_owners_and_generated_index_is_clean(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self.create_lifecycle_layout(root)
            write_fixture_file(
                root,
                ".context/project.md",
                "# Project Context\n\n"
                "Purpose: keep compact current fixture context.\n"
                "Read when: changing or checking the fixture.\n"
                "Update when: fixture context changes.\n\n"
                "`.context/scientific-practice.md` is the stable scientific contract.\n\n"
                "**What could make the result wrong even if the code runs**: stale routing.\n"
                "**Smallest useful check**: compare discovery with the generated inventory.\n"
                "**Current evidence and limits**: deterministic fixture only.\n",
            )
            owners = (
                (".context/task-board.md", "task", "tasks move"),
                (".context/active/pipeline-overview.md", "pipeline stage", "stages change"),
            )
            for owner, topic, trigger in owners:
                write_fixture_file(
                    root,
                    owner,
                    "# Reviewed Owner\n\n"
                    f"Purpose: own the current fixture {topic}.\n"
                    f"Read when: revisiting a fixture {topic}.\n"
                    f"Update when: {trigger}.\n",
                )
            write_fixture_file(root, "src/example.py", "VALUE = 1\n")
            apply_index_sync(plan_index_sync(FILESYSTEM_CATALOG, root))

            findings = project_findings(root)

            self.assertEqual((), findings)

class HealthBoundaryTests(unittest.TestCase):
    def test_linked_target_and_linked_ancestor_raise_health_error_when_supported(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            real = root / "real"
            real.mkdir()
            child = real / "child"
            child.mkdir()
            linked = root / "linked"
            try:
                linked.symlink_to(real, target_is_directory=True)
            except OSError as exc:
                self.skipTest(f"directory symlink creation is unavailable: {exc}")

            for target in (linked, linked / "child"):
                with self.subTest(target=target), self.assertRaisesRegex(
                    health.HealthError,
                    "symlink|junction|reparse",
                ):
                    health.check_project(FILESYSTEM_CATALOG, target)

    def test_owner_discovery_reports_case_only_collisions_when_supported(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            active = root / ".context" / "active"
            active.mkdir(parents=True)
            (active / "CaseOwner.md").write_text("# One\n", encoding="utf-8")
            (active / "caseowner.md").write_text("# Two\n", encoding="utf-8")
            if len(tuple(active.iterdir())) < 2:
                self.skipTest("filesystem does not support case-distinct sibling names")

            discovery = health.discover_specialized_owners(root)

            self.assertEqual(1, len(discovery.conflicts))
            self.assertIn("differs from", discovery.conflicts[0])

    def test_invalid_utf8_template_resource_raises_health_error(self) -> None:
        original = FILESYSTEM_CATALOG.get("template/AGENTS.md")
        invalid_content = b"\xff"
        invalid_entry = ResourceEntry(
            resource_id=original.resource_id,
            collection=original.collection,
            relative_path=original.relative_path,
            content=invalid_content,
            sha256=hashlib.sha256(invalid_content).hexdigest(),
        )
        template_entries = tuple(
            invalid_entry if entry.resource_id == invalid_entry.resource_id else entry
            for entry in FILESYSTEM_CATALOG.template_entries
        )
        invalid_catalog = ResourceCatalog(
            template_entries=template_entries,
            bundle_sha256=calculate_bundle_sha256(template_entries),
        )

        with self.assertRaisesRegex(
            health.HealthError,
            "not valid UTF-8: AGENTS.md",
        ):
            health.check_template_resources(invalid_catalog)


class DraftOwnerReviewTests(unittest.TestCase):
    def test_draft_marker_is_reported_in_any_folder_but_not_when_quoted(self) -> None:
        """Everything under `.context/` is current context, so no folder is exempt."""

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            marker = f"**{health.DRAFT_CONTEXT_MARKER}**: review this context.\n"
            write_fixture_file(root, ".context/methods/method-validation.md", marker)
            write_fixture_file(
                root,
                ".context/MAINTENANCE.md",
                f"Remove `{health.DRAFT_CONTEXT_MARKER}` after review.\n",
            )
            write_fixture_file(root, ".context/reference/example.md", marker)

            findings: list[health.Finding] = []
            health.check_draft_owners(root, findings)

            self.assertEqual(
                [".context/methods/method-validation.md", ".context/reference/example.md"],
                [finding.path for finding in findings],
            )
            self.assertEqual(health.UNFINISHED, findings[0].severity)


if __name__ == "__main__":
    unittest.main()
