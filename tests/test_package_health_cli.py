from __future__ import annotations

import contextlib
import io
import json
import sys
import tempfile
import unittest
from unittest import mock
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from scientific_project_context import (  # noqa: E402
    DISTRIBUTION_NAME,
    __version__,
)
from scientific_project_context import cli, health, history, reporting  # noqa: E402
from scientific_project_context.project import (  # noqa: E402
    apply_index_sync,
    build_claude_skill_stub,
    plan_index_sync,
    without_package_stamp,
)
from scientific_project_context.resources import (  # noqa: E402
    ResourceCatalog,
    load_filesystem_resources,
)


PROJECT_CONTEXT = """# Project Context

Purpose: keep the fixture's current scientific and execution context compact.
Read when: changing or checking the fixture analysis.
Update when: the fixture purpose, method, evidence, or next step changes.

## Purpose and Useful Outcome

**What this project does**: Analyze a fixed three-value dataset and report its arithmetic mean.

**Who uses the result and what useful outcome they need**: A manuscript author needs a checked companion result.

## Current Reality

**Main files or components**: The project contains one fixed input and one analysis routine.

**How to run and check it**: Run the local analysis test.

## Current Work

**Current focus**: Confirm the companion result before review.

**Next meaningful step**: Retain the observed test result with the manuscript materials.

## Scientific and Artifact Context

**What must not be changed silently**: The fixed three-value input is protected scientific input.

**What could make the result wrong even if the code runs**: Parsing or averaging the wrong values would produce a plausible but incorrect mean.

**Smallest useful check**: Analyze values 1, 2, and 3; require an arithmetic mean of exactly 2.

**Current evidence and limits**: The fixed example passes locally; other encodings and datasets remain untested.

**Important assumptions or settings**: Each input value has equal weight.

**What later work relies on**: nothing yet

`.context/scientific-practice.md` is the stable scientific contract for this project.
"""


def create_initialized_project(root: Path, catalog: ResourceCatalog) -> None:
    """Create the starter project with reviewed scientific context."""

    for entry in catalog.starter_entries:
        destination = root.joinpath(*entry.relative_path.split("/"))
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_bytes(entry.content)
    (root / ".context" / "project.md").write_text(
        PROJECT_CONTEXT,
        encoding="utf-8",
    )


def tree_snapshot(root: Path) -> tuple[tuple[str, str, bytes | None], ...]:
    snapshot: list[tuple[str, str, bytes | None]] = []
    for path in sorted(root.rglob("*"), key=lambda item: item.as_posix()):
        relative = path.relative_to(root).as_posix()
        if path.is_dir():
            snapshot.append((relative, "directory", None))
        elif path.is_file():
            snapshot.append((relative, "file", path.read_bytes()))
        else:
            snapshot.append((relative, "other", None))
    return tuple(snapshot)


class PackageHealthCliTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary_directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary_directory.cleanup)
        self.root = Path(self.temporary_directory.name)
        self.project = self.root / "project"
        self.catalog = load_filesystem_resources(ROOT / "template")
        create_initialized_project(self.project, self.catalog)

    def run_json(self, target: Path | None = None) -> tuple[int, dict[str, object]]:
        output = io.StringIO()
        exit_code = cli.main(
            ["check", str(target or self.project), "--json"],
            catalog=self.catalog,
            stdout=output,
        )
        return exit_code, json.loads(output.getvalue())

    def test_clean_project_with_platform_paths_passes_with_common_identity(self) -> None:
        github_instructions = self.project / ".github" / "instructions.md"
        github_instructions.parent.mkdir()
        github_instructions.write_text("Project-owned agent instructions.\n", encoding="utf-8")
        claude_skill = self.project / ".claude" / "skills" / "example" / "SKILL.md"
        claude_skill.parent.mkdir(parents=True)
        claude_skill.write_text("# Project-owned skill\n", encoding="utf-8")

        exit_code, payload = self.run_json()

        self.assertEqual(0, exit_code)
        self.assertNotIn("result", payload)
        self.assertEqual("check", payload["operation"])
        self.assertEqual(reporting.REPORT_SCHEMA_VERSION, payload["report_schema_version"])
        self.assertEqual(
            {health.BROKEN: 0, health.UNFINISHED: 0, health.NOTED: 0},
            payload["observed"],
        )
        self.assertEqual([], payload["findings"])
        self.assertIn("structure only", payload["validation_boundary"])
        target = payload["target"]
        self.assertIsInstance(target, dict)
        assert isinstance(target, dict)
        self.assertTrue(Path(str(target["path"])).samefile(self.project))

        producer = payload["producer"]
        self.assertIsInstance(producer, dict)
        assert isinstance(producer, dict)
        self.assertEqual(DISTRIBUTION_NAME, producer["distribution"])
        self.assertEqual(__version__, producer["version"])
        self.assertEqual(self.catalog.bundle_sha256, producer["resource_bundle_sha256"])
        for init_only_field in (
            "mode",
            "dry_run",
            "semantic_initialization",
            "context_adoption",
        ):
            self.assertNotIn(init_only_field, payload)

    def test_a_project_with_no_routing_block_is_told_it_is_not_active(self) -> None:
        agents = self.project / "AGENTS.md"
        text = agents.read_text(encoding="utf-8")
        begin = text.index("<!-- BEGIN SPCTX PROJECT CONTEXT ROUTING v1 -->")
        end_marker = "<!-- END SPCTX PROJECT CONTEXT ROUTING v1 -->"
        end = text.index(end_marker) + len(end_marker)
        agents.write_text(text[:begin] + text[end:], encoding="utf-8")

        exit_code, payload = self.run_json()

        self.assertEqual(0, exit_code)
        self.assertEqual(
            ["DH-ROUTE-005"], [item["check_id"] for item in payload["findings"]]
        )
        self.assertEqual("absent", payload["state"]["agent_route"])

        output = io.StringIO()
        cli.main(["check", str(self.project)], catalog=self.catalog, stdout=output)
        self.assertIn("Agent routing: not active", output.getvalue())

    def test_project_additions_outside_the_scientific_core_are_allowed(self) -> None:
        practice = self.project / ".context/scientific-practice.md"
        practice.write_text(
            practice.read_text(encoding="utf-8")
            + "\n## Project Convention\n\nUse the accepted local reference dataset.\n",
            encoding="utf-8",
        )

        exit_code, payload = self.run_json()

        self.assertEqual(0, exit_code)
        self.assertEqual([], payload["findings"])

    def test_untouched_practice_contract_is_reported_without_being_a_finding(self) -> None:
        exit_code, payload = self.run_json()

        self.assertEqual(0, exit_code)
        self.assertEqual([], payload["findings"])
        self.assertEqual("none", payload["state"]["practice_notes"])

        output = io.StringIO()
        cli.main(["check", str(self.project)], catalog=self.catalog, stdout=output)
        self.assertIn("This project's own practice notes: none yet", output.getvalue())

    def test_answering_the_practice_prompts_settles_the_contract(self) -> None:
        """Saying the shared core is enough counts; leaving the prompts as shipped does not."""

        practice = self.project / ".context/scientific-practice.md"
        text = practice.read_text(encoding="utf-8")
        head, _, tail = text.partition("## This Project's Practice")
        _, _, rest = tail.partition("## Keeping Application Proportional")
        practice.write_text(
            head
            + "## This Project's Practice\n\nThe shared core is the whole of what this work owes.\n\n"
            + "## Keeping Application Proportional"
            + rest,
            encoding="utf-8",
        )

        _, payload = self.run_json()

        self.assertEqual("present", payload["state"]["practice_notes"])

    def test_a_section_the_package_does_not_ship_also_counts(self) -> None:
        practice = self.project / ".context/scientific-practice.md"
        practice.write_text(
            practice.read_text(encoding="utf-8")
            + "\n## Reporting Convention\n\nReport replication at the animal level.\n",
            encoding="utf-8",
        )

        _, payload = self.run_json()

        self.assertEqual("present", payload["state"]["practice_notes"])

    def test_an_empty_relied_on_list_is_reported_as_exploratory(self) -> None:
        """The default is exploratory; the report says so instead of leaving it implicit."""

        _, payload = self.run_json()

        self.assertEqual("nothing_named", payload["state"]["relied_on"])

        output = io.StringIO()
        cli.main(["check", str(self.project)], catalog=self.catalog, stdout=output)
        self.assertIn("stays exploratory until something is added", output.getvalue())

    def test_a_named_relied_on_item_is_reported_back(self) -> None:
        project_context = self.project / ".context/project.md"
        project_context.write_text(
            PROJECT_CONTEXT.replace(
                "**What later work relies on**: nothing yet",
                "**What later work relies on**: the exclusion rule for saturated traces",
            ),
            encoding="utf-8",
        )

        _, payload = self.run_json()

        self.assertEqual("named", payload["state"]["relied_on"])

    def test_an_unanswered_starter_prompt_is_counted_not_mistaken_for_an_answer(self) -> None:
        project_context = self.project / ".context/project.md"
        project_context.write_text(
            PROJECT_CONTEXT.replace(
                "**What later work relies on**: nothing yet",
                "**What later work relies on**: [the settled choices later work assumes]",
            ),
            encoding="utf-8",
        )

        _, payload = self.run_json()

        self.assertEqual("unanswered", payload["state"]["relied_on"])
        self.assertEqual(
            [{"path": "AGENTS.md", "unanswered": 6}, {"path": ".context/project.md", "unanswered": 1}],
            payload["state"]["starter_prompts"],
        )

        output = io.StringIO()
        cli.main(["check", str(self.project)], catalog=self.catalog, stdout=output)
        self.assertIn("Starter prompts still holding their shipped text", output.getvalue())
    def test_context_pointing_at_a_vanished_file_is_reported(self) -> None:
        project_context = self.project / ".context/project.md"
        project_context.write_text(
            project_context.read_text(encoding="utf-8")
            + "\nThe analysis lives in `.context/gone.md`.\n",
            encoding="utf-8",
        )

        exit_code, payload = self.run_json()

        self.assertEqual(0, exit_code)
        stale = [item for item in payload["findings"] if item["check_id"] == "DH-STALE-001"]
        self.assertEqual(1, len(stale))
        self.assertEqual(".context/gone.md", stale[0]["evidence"])
        self.assertEqual(health.UNFINISHED, stale[0]["severity"])

    def test_paths_that_are_not_pointers_are_left_alone(self) -> None:
        """Ratios, globs, absolute paths, and trees the project lacks are not drift."""

        project_context = self.project / ".context/project.md"
        project_context.write_text(
            project_context.read_text(encoding="utf-8")
            + "\nSee `F340/F380`, `data/*.xls`, `/etc/hosts.conf`, and `.github/workflows/ci.yml`.\n",
            encoding="utf-8",
        )

        _, payload = self.run_json()

        self.assertEqual([], [i for i in payload["findings"] if i["check_id"] == "DH-STALE-001"])

    def test_paths_the_repository_ignores_are_not_reported_missing(self) -> None:
        """Inputs that exist only where the analysis runs were reported, and prose was bent to clear it."""

        (self.project / ".gitignore").write_text(
            "# local inputs\ndata/*\n!data/keep.csv\n*.tif\nscratch/\n", encoding="utf-8"
        )
        (self.project / "data").mkdir()
        (self.project / "src").mkdir()
        (self.project / "results").mkdir()
        (self.project / "results" / ".gitignore").write_text("*\n", encoding="utf-8")
        project_context = self.project / ".context/project.md"
        project_context.write_text(
            project_context.read_text(encoding="utf-8")
            + "\nInputs: `data/samples.csv`, `data/raw/run1.csv`, `src/frame.tif`, "
            "`results/fit/summary.csv`, `src/scratch/tmp.py`, `data/keep.csv`, `src/missing.py`.\n",
            encoding="utf-8",
        )

        _, payload = self.run_json()

        self.assertEqual(
            ["data/keep.csv", "src/missing.py"],
            [i["evidence"] for i in payload["findings"] if i["check_id"] == "DH-STALE-001"],
        )

    def test_paths_in_lines_that_point_into_git_history_are_not_reported(self) -> None:
        """A retired file named "at commit X" is a pointer into history, not drift."""

        (self.project / "src").mkdir()
        project_context = self.project / ".context/project.md"
        project_context.write_text(
            project_context.read_text(encoding="utf-8")
            + "\nThe old runner `src/old_runner.py` is at commit `a882412`.\n"
            + "Read it with `git show v1:src/older.py`; `src/gone.py` is not there.\n"
            + "\n| Retired step | commit `9f97c0a` | `src/step.py` |\n",
            encoding="utf-8",
        )

        _, payload = self.run_json()

        self.assertEqual([], [i for i in payload["findings"] if i["check_id"] == "DH-STALE-001"])

    def test_a_link_to_a_missing_file_is_reported_once(self) -> None:
        (self.project / ".context" / "method.md").write_text(
            "# Method\n\nPurpose: the method.\nRead when: changing it.\nUpdate when: it changes.\n\n"
            "See [notes](notes.md), [notes again](notes.md#top), [the guide](../docs/guide.md), "
            "[a site](https://example.org/x.md), [here](#method), and [project](project.md).\n"
            "Retired: [old plan](old-plan.md) at commit `abc1234`.\n",
            encoding="utf-8",
        )
        (self.project / ".gitignore").write_text("docs/\n", encoding="utf-8")
        apply_index_sync(plan_index_sync(self.catalog, self.project))

        _, payload = self.run_json()

        links = [i for i in payload["findings"] if i["check_id"] == "DH-LINK-001"]
        self.assertEqual(["notes.md"], [i["evidence"] for i in links])
        self.assertEqual(".context/method.md", links[0]["path"])
        self.assertEqual(health.UNFINISHED, links[0]["severity"])

    def test_a_percent_encoded_link_to_an_existing_file_is_not_reported(self) -> None:
        (self.project / "docs").mkdir()
        (self.project / "docs" / "My Report.md").write_text("# Report\n", encoding="utf-8")
        agents = self.project / "AGENTS.md"
        agents.write_text(
            agents.read_text(encoding="utf-8") + "\nSee the [report](docs/My%20Report.md).\n",
            encoding="utf-8",
        )

        _, payload = self.run_json()

        self.assertEqual([], [i for i in payload["findings"] if i["check_id"] == "DH-LINK-001"])

    def test_current_package_text_is_never_called_earlier(self) -> None:
        """A region a later release leaves unchanged matches its earlier digest too."""

        current = {}
        for key, path, begin, end in (
            ("practice_core", ".context/scientific-practice.md", health.SCIENTIFIC_PRACTICE_BEGIN, health.SCIENTIFIC_PRACTICE_END),
            ("routing", "AGENTS.md", health.CONTEXT_ROUTE_BEGIN, health.CONTEXT_ROUTE_END),
        ):
            _, block = health.extract_managed_block((self.project / path).read_text(encoding="utf-8"), begin, end)
            current[key] = {history.region_digest(without_package_stamp(block)): ("0.1.0.dev20",)}
        for name in health.AGENT_SKILLS:
            body = health.parse_agent_skill_content(
                (self.project / ".agents/skills" / name / "SKILL.md").read_bytes()
            ).body
            current[f"skill:{name}"] = {history.region_digest(without_package_stamp(body)): ("0.1.0.dev20",)}

        with mock.patch.dict(history.EARLIER_PACKAGED_REGIONS, current):
            _, payload = self.run_json()

        self.assertEqual([], payload["state"]["earlier_package_text"])
        self.assertEqual([], payload["findings"])

    def test_public_docs_are_checked_for_missing_paths_and_links(self) -> None:
        (self.project / "docs").mkdir()
        (self.project / "src").mkdir()
        (self.project / "README.md").write_text(
            "# Fixture\n\nRun `src/run.py`. See [the guide](docs/guide.md) and [usage](docs/usage.md).\n",
            encoding="utf-8",
        )
        (self.project / "docs" / "usage.md").write_text("See [missing](gone.md).\n", encoding="utf-8")

        _, payload = self.run_json()

        public = sorted(
            (i["check_id"], i["path"], i["evidence"])
            for i in payload["findings"]
            if i["category"] == "public-docs"
        )
        self.assertEqual(
            [
                ("DH-LINK-001", "README.md", "docs/guide.md"),
                ("DH-LINK-001", "docs/usage.md", "gone.md"),
                ("DH-STALE-001", "README.md", "src/run.py"),
            ],
            public,
        )

    def test_readme_repeating_context_is_reported_only_for_long_passages(self) -> None:
        long_passage = (
            "Every excluded recording needs a specific recorded reason that a reviewer can check "
            "against the acquisition notes kept beside the raw data folder later."
        )
        short_passage = "Recordings shorter than ten minutes are excluded from the main cohort analysis."
        (self.project / ".context" / "curation.md").write_text(
            f"# Curation\n\nPurpose: curation.\nRead when: curation.\nUpdate when: curation.\n\n{long_passage}\n\n{short_passage}\n",
            encoding="utf-8",
        )
        apply_index_sync(plan_index_sync(self.catalog, self.project))
        (self.project / "README.md").write_text(f"# Fixture\n\n{long_passage}\n\n{short_passage}\n", encoding="utf-8")

        _, payload = self.run_json()

        pairs = [
            (p["path"], p["other"], p["words"])
            for p in payload["repeated_passages"]
            if "README.md" in (p["path"], p["other"])
        ]
        self.assertEqual(1, len(pairs))
        self.assertGreaterEqual(pairs[0][2], 20)

    def test_inventory_measures_documents_and_finds_what_names_them(self) -> None:
        """A retired document broke a script that read it by path; the search must be reliable."""

        (self.project / ".context" / "findings.md").write_text(
            "# Findings\n\nPurpose: answers.\nRead when: answers.\nUpdate when: an answer changes.\n\n"
            "## Rates\n\nMeasured 2026-10-30 on the panel. See [project](project.md).\n",
            encoding="utf-8",
        )
        apply_index_sync(plan_index_sync(self.catalog, self.project))
        (self.project / "scripts").mkdir()
        (self.project / "scripts" / "verify.py").write_text(
            'FINDINGS = ".context/findings.md"\nOLD = ".context/retired.md"\n', encoding="utf-8"
        )
        (self.project / "scripts" / "history.py").write_text(
            "# was .context/older.md at commit `abc1234`\n", encoding="utf-8"
        )
        (self.project / "results").mkdir()
        (self.project / "results" / "notes.txt").write_text(".context/elsewhere.md\n", encoding="utf-8")
        (self.project / ".gitignore").write_text("results/\n", encoding="utf-8")
        before = tree_snapshot(self.project)

        output = io.StringIO()
        cli.main(["check", str(self.project), "--inventory", "--json"], catalog=self.catalog, stdout=output)
        payload = json.loads(output.getvalue())

        self.assertEqual(before, tree_snapshot(self.project))
        inventory = payload["inventory"]
        findings = next(d for d in inventory["documents"] if d["path"] == ".context/findings.md")
        self.assertEqual(["scripts/verify.py"], findings["named_by"])
        self.assertEqual(1, findings["sections"])
        self.assertEqual(1, findings["dated_lines"])
        self.assertEqual(1, findings["links_out"])
        self.assertEqual("an answer changes.", findings["update_when"])
        self.assertEqual(
            [("scripts/verify.py", 2, ".context/retired.md")],
            [(m["path"], m["line"], m["target"]) for m in inventory["missing"]],
        )
        self.assertNotIn("inventory", self.run_json()[1])
        human = io.StringIO()
        cli.main(["check", str(self.project), "--inventory"], catalog=self.catalog, stdout=human)
        self.assertIn("Names of context documents that are not there: 1", human.getvalue())
        self.assertIn("1 dated lines, 1 Markdown link;", human.getvalue())

    def test_inventory_reads_directories_a_whitelist_gitignore_keeps(self) -> None:
        (self.project / "docs").mkdir()
        (self.project / "docs" / "notes.md").write_text("See `.context/project.md`.\n", encoding="utf-8")
        (self.project / ".gitignore").write_text("*\n!*/\n!*.md\n", encoding="utf-8")

        output = io.StringIO()
        cli.main(["check", str(self.project), "--inventory", "--json"], catalog=self.catalog, stdout=output)

        documents = json.loads(output.getvalue())["inventory"]["documents"]
        project = next(d for d in documents if d["path"] == ".context/project.md")
        self.assertIn("docs/notes.md", project["named_by"])

    def test_a_link_in_the_instruction_file_is_checked_too(self) -> None:
        agents = self.project / "AGENTS.md"
        agents.write_text(
            agents.read_text(encoding="utf-8") + "\nSee the [run guide](docs/run.md).\n",
            encoding="utf-8",
        )

        _, payload = self.run_json()

        self.assertEqual(
            ["docs/run.md"],
            [i["evidence"] for i in payload["findings"] if i["check_id"] == "DH-LINK-001"],
        )

    def append(self, relative: str, text: str) -> None:
        path = self.project / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        before = path.read_text(encoding="utf-8") if path.exists() else ""
        path.write_text(before + text, encoding="utf-8")

    def path_findings(self, payload: dict[str, object], check_id: str) -> list[tuple[str, str]]:
        return [(i["path"], i["evidence"]) for i in payload["findings"] if i["check_id"] == check_id]

    def test_every_missing_path_and_link_is_kept_and_the_human_report_shows_eight_of_each(self) -> None:
        """A cap of eight hid every later finding, including ones in instructions and public docs."""

        (self.project / "src").mkdir()
        (self.project / "CONTRIBUTING.md").write_text("Run `src/later.py`.\n", encoding="utf-8")
        (self.project / "README.md").write_text("# Fixture\n\nSee [the guide](docs/guide.md).\n", encoding="utf-8")
        for in_context, more in ((7, None), (10, 3)):
            with self.subTest(in_context=in_context):
                (self.project / ".context" / "steps.md").write_text(
                    "# Steps\n\nPurpose: steps.\nRead when: steps.\nUpdate when: a step changes.\n\n"
                    + "".join(
                        f"Step {n} runs `src/gone{n}.py`; see [step {n}](gone{n}.md).\n"
                        for n in range(in_context)
                    ),
                    encoding="utf-8",
                )
                apply_index_sync(plan_index_sync(self.catalog, self.project))

                _, payload = self.run_json()

                stale = self.path_findings(payload, "DH-STALE-001")
                links = self.path_findings(payload, "DH-LINK-001")
                self.assertEqual(in_context + 1, len(stale))
                self.assertEqual(("CONTRIBUTING.md", "src/later.py"), stale[-1])
                self.assertEqual(in_context + 1, len(links))
                self.assertEqual(("README.md", "docs/guide.md"), links[-1])
                self.assertEqual(len(stale) + len(links), len(payload["findings"]))
                self.assertEqual(len(payload["findings"]), payload["observed"][health.UNFINISHED])

                human = io.StringIO()
                cli.main(["check", str(self.project)], catalog=self.catalog, stdout=human)
                text = human.getvalue()
                self.assertEqual(8, text.count("(DH-STALE-001)"))
                self.assertEqual(8, text.count("(DH-LINK-001)"))
                if more is None:
                    self.assertNotIn("more DH-", text)
                else:
                    self.assertIn(f"- {more} more DH-STALE-001 observations in `--json`", text)
                    self.assertIn(f"- {more} more DH-LINK-001 observations in `--json`", text)

    def test_paths_written_relative_to_their_document_are_read_from_its_folder(self) -> None:
        (self.project / "src").mkdir()
        (self.project / "src" / "present.py").write_text("", encoding="utf-8")
        (self.project / ".context" / "method.md").write_text(
            "# Method\n\nPurpose: the method.\nRead when: changing it.\nUpdate when: it changes.\n",
            encoding="utf-8",
        )
        apply_index_sync(plan_index_sync(self.catalog, self.project))
        (self.project / ".gitignore").write_text("src/local/\n", encoding="utf-8")
        self.append(
            ".context/project.md",
            "\nSee `./method.md`, `./gone.md`, `../src/present.py`, `../src/missing.py`, "
            "`../src/local/run.py`, `../../outside/file.md`, `src/../src/odd.py`, "
            "and `src/also_missing.py`.\n"
            "The old `../src/old.py` is at commit `abc1234`.\n"
            "\n```text\n`../src/fenced.py`\n```\n",
        )
        self.append(".github/instructions/run.instructions.md", "Run `../../src/tool.py`; read `./notes.md`.\n")

        _, payload = self.run_json()

        self.assertEqual(
            [
                (".context/project.md", "./gone.md"),
                (".context/project.md", "../src/missing.py"),
                (".context/project.md", "src/also_missing.py"),
                (".github/instructions/run.instructions.md", "../../src/tool.py"),
                (".github/instructions/run.instructions.md", "./notes.md"),
            ],
            self.path_findings(payload, "DH-STALE-001"),
        )

    def test_a_path_under_the_earlier_context_folder_is_reported_once_that_folder_is_gone(self) -> None:
        self.append(
            ".context/project.md",
            "\nThe plan is in `.design/plan.md` and `../.design/notes.md`; "
            "a proposed tree would hold `proposed/new.md`.\n"
            "The old summary `.design/summary.md` is at commit `abc1234`.\n",
        )

        _, payload = self.run_json()

        stale = [i for i in payload["findings"] if i["check_id"] == "DH-STALE-001"]
        self.assertEqual([".design/plan.md", "../.design/notes.md"], [i["evidence"] for i in stale])
        self.assertIn("earlier versions", stale[0]["message"])

        (self.project / ".design").mkdir()
        _, payload = self.run_json()

        stale = [i for i in payload["findings"] if i["check_id"] == "DH-STALE-001"]
        self.assertEqual([".design/plan.md", "../.design/notes.md"], [i["evidence"] for i in stale])
        self.assertNotIn("earlier versions", stale[0]["message"])

    def test_known_instruction_files_are_checked_and_nothing_outside_them_is_read(self) -> None:
        (self.project / "src").mkdir()
        self.append("AGENTS.md", "\nRun `src/agents_tool.py`.\n")
        self.append("CONTRIBUTING.md", "Run `src/contributing_tool.py`.\n")
        self.append(
            ".github/instructions/a.instructions.md",
            "Run `src/scoped_tool.py`; see [the guide](../../docs/guide.md).\n",
        )
        self.append(".github/instructions/style.mdc", "Run `src/mdc_tool.py`.\n")
        self.append(".github/copilot-instructions.md", "Run `src/ignored_tool.py`.\n")
        self.append(".cursorrules", "Run `src/cursorrules_tool.py`.\n")
        (self.project / ".gitignore").write_text(".github/copilot-instructions.md\n", encoding="utf-8")
        outside = self.root / "outside"
        (outside / "rules").mkdir(parents=True)
        (outside / "CLAUDE.md").write_text("Run `src/linked_tool.py`.\n", encoding="utf-8")
        (outside / "rules" / "linked.md").write_text("Run `src/ancestor_tool.py`.\n", encoding="utf-8")
        try:
            (self.project / "CLAUDE.md").symlink_to(outside / "CLAUDE.md")
            (self.project / ".cursor").symlink_to(outside, target_is_directory=True)
        except OSError as exc:
            self.skipTest(f"symlink creation is unavailable: {exc}")

        _, payload = self.run_json()

        stale = [i for i in payload["findings"] if i["check_id"] == "DH-STALE-001"]
        self.assertEqual(
            [
                ("AGENTS.md", "src/agents_tool.py"),
                (".github/instructions/a.instructions.md", "src/scoped_tool.py"),
                ("CONTRIBUTING.md", "src/contributing_tool.py"),
            ],
            [(i["path"], i["evidence"]) for i in stale],
        )
        self.assertEqual({"routing"}, {i["category"] for i in stale})
        self.assertTrue(all(i["message"].startswith("An instruction file") for i in stale))
        self.assertEqual(
            [(".github/instructions/a.instructions.md", "../../docs/guide.md")],
            self.path_findings(payload, "DH-LINK-001"),
        )

    def test_command_syntax_in_inline_code_is_not_an_unanswered_prompt(self) -> None:
        agents = self.project / "AGENTS.md"
        before = self.run_json()[1]["state"]["starter_prompts"][0]["unanswered"]
        agents.write_text(
            agents.read_text(encoding="utf-8")
            + "\nRun `python scripts/run.py [--input <name>]` or `make [target]`; tables use `[figure_inputs]`.\n",
            encoding="utf-8",
        )

        after = self.run_json()[1]["state"]["starter_prompts"][0]["unanswered"]

        self.assertEqual(before, after)

    def test_a_relied_on_line_that_opens_with_nothing_names_nothing(self) -> None:
        project_context = self.project / ".context/project.md"
        cases = {
            "nothing is frozen. Only the user freezes an exact output directory here.": "nothing_named",
            "None; every result is exploratory.": "nothing_named",
            "nothing except the curation table.": "named",
            "None of the raw recordings under `data/raw/` may be edited; the fitted model.": "named",
            "Nothing in `raw/` may be edited.": "named",
            "Nothing yet.": "nothing_named",
            "the saved curation and the readout units.": "named",
        }
        for value, expected in cases.items():
            with self.subTest(value=value):
                project_context.write_text(
                    PROJECT_CONTEXT.replace(
                        "**What later work relies on**: nothing yet",
                        f"**What later work relies on**: {value}",
                    ),
                    encoding="utf-8",
                )
                self.assertEqual(expected, self.run_json()[1]["state"]["relied_on"])

    def test_the_relied_on_field_is_read_under_its_new_and_earlier_titles(self) -> None:
        """The field was renamed for plainer wording; no project has to rename it."""

        project_context = self.project / ".context/project.md"
        for title in ("What later work depends on", "What later work relies on"):
            with self.subTest(title=title):
                project_context.write_text(
                    PROJECT_CONTEXT.replace(
                        "**What later work relies on**: nothing yet",
                        f"**{title}**: the saved curation table.",
                    ),
                    encoding="utf-8",
                )
                self.assertEqual("named", self.run_json()[1]["state"]["relied_on"])

    def test_a_missing_pointer_is_reported_when_the_project_uses_pointers(self) -> None:
        """A skill a newer version ships has no pointer until `init --claude` adds it."""

        names = list(health.AGENT_SKILLS)
        for name in names[:-1]:
            canonical = self.project / ".agents/skills" / name / "SKILL.md"
            parts = health.parse_agent_skill_content(canonical.read_bytes())
            pointer = self.project / ".claude/skills" / name / "SKILL.md"
            pointer.parent.mkdir(parents=True)
            pointer.write_bytes(build_claude_skill_stub(name, parts.description))

        _, payload = self.run_json()

        missing = [i for i in payload["findings"] if i["check_id"] == "DH-SKILL-005"]
        self.assertEqual([f".claude/skills/{names[-1]}/SKILL.md"], [i["path"] for i in missing])

    def test_no_pointer_is_expected_when_the_project_uses_none(self) -> None:
        _, payload = self.run_json()

        self.assertEqual([], [i for i in payload["findings"] if i["check_id"] == "DH-SKILL-005"])

    def test_an_earlier_packaged_core_and_route_are_named_as_an_upgrade_not_an_edit(self) -> None:
        """A branch that merged an older copy, or a project not yet upgraded, holds package text."""

        practice = self.project / ".context/scientific-practice.md"
        old_core = practice.read_text(encoding="utf-8").replace(
            "A plausible agent-generated explanation is not evidence.",
            "A plausible agent-generated explanation is still not evidence.",
        )
        practice.write_text(old_core, encoding="utf-8")
        agents = self.project / "AGENTS.md"
        agents.write_text(
            agents.read_text(encoding="utf-8").replace("Open only what the task needs.", "Open what you need."),
            encoding="utf-8",
        )
        regions = {}
        for key, path, begin, end in (
            ("practice_core", practice, health.SCIENTIFIC_PRACTICE_BEGIN, health.SCIENTIFIC_PRACTICE_END),
            ("routing", agents, health.CONTEXT_ROUTE_BEGIN, health.CONTEXT_ROUTE_END),
        ):
            _, block = health.extract_managed_block(path.read_text(encoding="utf-8"), begin, end)
            regions[key] = {
                history.region_digest(without_package_stamp(block)): ("0.1.0.dev20", "0.1.0.dev21")
            }

        with mock.patch.dict(history.EARLIER_PACKAGED_REGIONS, regions):
            _, payload = self.run_json()
            output = io.StringIO()
            cli.main(["check", str(self.project)], catalog=self.catalog, stdout=output)

        core = next(i for i in payload["findings"] if i["check_id"] == "DH-PRACTICE-001")
        self.assertEqual(health.UNFINISHED, core["severity"])
        self.assertIn("0.1.0.dev20 to 0.1.0.dev21", core["message"])
        route = next(i for i in payload["findings"] if i["check_id"] == "DH-ROUTE-004")
        self.assertIn("earlier package text", route["evidence"])
        self.assertEqual(
            ["routing block", "scientific-practice core"],
            [item["region"] for item in payload["state"]["earlier_package_text"]],
        )
        self.assertIn("Text from an earlier package version", output.getvalue())

    def test_an_edited_core_that_no_package_shipped_stays_broken(self) -> None:
        practice = self.project / ".context/scientific-practice.md"
        practice.write_text(
            practice.read_text(encoding="utf-8").replace("not evidence.", "evidence enough.", 1),
            encoding="utf-8",
        )

        _, payload = self.run_json()

        core = next(i for i in payload["findings"] if i["check_id"] == "DH-PRACTICE-001")
        self.assertEqual(health.BROKEN, core["severity"])
        self.assertEqual([], payload["state"]["earlier_package_text"])

    def test_an_overlong_routing_line_is_reported_as_too_long_not_missing(self) -> None:
        (self.project / ".context" / "method.md").write_text(
            "# Method\n\nPurpose: " + "word " * 70 + "\nRead when: changing it.\nUpdate when: it changes.\n",
            encoding="utf-8",
        )

        _, payload = self.run_json()

        guide = [i for i in payload["findings"] if i["check_id"] == "DH-GUIDE-001"]
        self.assertEqual(1, len(guide))
        self.assertIn("too long", guide[0]["message"])
        self.assertIn("over 280 characters", guide[0]["evidence"])
        self.assertIn("Purpose (349)", guide[0]["evidence"])
        self.assertNotIn("missing", guide[0]["evidence"])

    def test_plain_report_names_each_repeated_pair(self) -> None:
        """A count alone gave the reader nowhere to start."""

        passage = (
            "Every excluded recording needs a specific recorded reason that a reviewer "
            "can check against the acquisition notes later."
        )
        second = "Calibration files stay beside the raw traces so each fitted gain stays traceable."
        for name in ("curation", "tasks"):
            (self.project / ".context" / f"{name}.md").write_text(
                f"# {name}\n\nPurpose: {name}.\nRead when: {name}.\nUpdate when: {name}.\n\n"
                f"{passage}\n\n{name}\n\n{second}\n",
                encoding="utf-8",
            )

        output = io.StringIO()
        cli.main(["check", str(self.project)], catalog=self.catalog, stdout=output)

        human = output.getvalue()
        self.assertIn("Passages repeated among your own documents: 1", human)
        self.assertIn(".context/curation.md repeats .context/tasks.md", human)
        self.assertIn("; 1 further shared passages", human)
        self.assertIn("specific recorded reason", human)

    def test_modified_scientific_core_is_reported_as_broken_without_failing_the_run(self) -> None:
        practice = self.project / ".context/scientific-practice.md"
        practice.write_text(
            practice.read_text(encoding="utf-8").replace(
                "A plausible agent-generated explanation is not evidence.",
                "A plausible agent-generated explanation might be evidence.",
            ),
            encoding="utf-8",
        )

        exit_code, payload = self.run_json()

        self.assertEqual(0, exit_code)
        self.assertEqual(1, payload["observed"][health.BROKEN])
        self.assertIn("DH-PRACTICE-001", [item["check_id"] for item in payload["findings"]])
        core = next(i for i in payload["findings"] if i["check_id"] == "DH-PRACTICE-001")
        # After an upgrade the old core is the package's text, so blaming the project misleads.
        self.assertIn("the package was updated", core["message"])
        self.assertIn("spctx show .context/scientific-practice.md", core["next_action"])

    def test_missing_project_route_is_left_to_init_not_reported_every_run(self) -> None:
        project_context = self.project / ".context/project.md"
        project_context.write_text(
            PROJECT_CONTEXT.replace(
                "`.context/scientific-practice.md` is the stable scientific contract for this project.\n",
                "",
            ),
            encoding="utf-8",
        )

        exit_code, payload = self.run_json()

        self.assertEqual(0, exit_code)
        self.assertEqual([], payload["findings"])

    def test_unfinished_human_and_json_outputs_are_equivalent_and_do_not_write(self) -> None:
        owner = self.project / ".context" / "active" / "method.md"
        owner.parent.mkdir()
        owner.write_text(
            "DRAFT CONTEXT - REVIEW REQUIRED\n\n"
            "Purpose: record the current method.\n"
            "Read when: changing the method.\n"
            "Update when: the method changes.\n",
            encoding="utf-8",
        )
        apply_index_sync(plan_index_sync(self.catalog, self.project))
        before = tree_snapshot(self.project)

        json_exit, payload = self.run_json()
        human_output = io.StringIO()
        human_exit = cli.main(
            ["check", str(self.project)],
            catalog=self.catalog,
            stdout=human_output,
        )

        self.assertEqual(0, json_exit)
        self.assertEqual(0, human_exit)
        self.assertEqual(
            {health.BROKEN: 0, health.UNFINISHED: 1, health.NOTED: 0},
            payload["observed"],
        )
        self.assertEqual(1, len(payload["findings"]))
        finding = payload["findings"][0]
        self.assertIsInstance(finding, dict)
        assert isinstance(finding, dict)
        self.assertEqual(health.UNFINISHED, finding["severity"])

        human = human_output.getvalue()
        self.assertNotIn("- Result:", human)
        self.assertIn(str(payload["validation_boundary"]), human)
        for key in (
            "check_id",
            "severity",
            "category",
            "path",
            "message",
            "evidence",
            "owner_doc",
            "next_action",
        ):
            self.assertIn(str(finding[key]), human)
        self.assertNotIn("- Dry run:", human)
        self.assertNotIn("Semantic initialization", human)
        self.assertEqual(before, tree_snapshot(self.project))

    def test_an_index_without_a_generated_list_is_broken_at_the_cli_boundary(self) -> None:
        (self.project / ".context" / "index.md").write_text(
            "# Context Index\n\n"
            "Purpose: route current context.\n"
            "Read when: selecting additional context.\n"
            "Update when: current context sources change.\n\n"
            "- `.context/project.md`\n"
            "- `docs/method-validation.md`\n",
            encoding="utf-8",
        )

        exit_code, payload = self.run_json()

        self.assertEqual(0, exit_code)
        self.assertEqual(
            {health.BROKEN: 1, health.UNFINISHED: 0, health.NOTED: 0},
            payload["observed"],
        )
        self.assertEqual("DH-ROUTE-001", payload["findings"][0]["check_id"])
        self.assertIn("spctx sync-index .", payload["findings"][0]["next_action"])

    def test_a_missing_starter_file_is_reported_as_broken_with_a_zero_exit(self) -> None:
        (self.project / "AGENTS.md").unlink()

        exit_code, payload = self.run_json()

        self.assertEqual(0, exit_code)
        self.assertGreater(payload["observed"][health.BROKEN], 0)
        self.assertEqual(health.BROKEN, payload["findings"][0]["severity"])

    def test_missing_target_returns_two_and_operation_error_report(self) -> None:
        missing = self.root / "missing"

        exit_code, payload = self.run_json(missing)

        self.assertEqual(2, exit_code)
        self.assertEqual("error", payload["result"])
        self.assertEqual("check", payload["operation"])
        self.assertEqual({"path": str(missing)}, payload["target"])
        self.assertIn("message", payload)
        producer = payload["producer"]
        self.assertEqual(self.catalog.bundle_sha256, producer["resource_bundle_sha256"])
        for init_only_field in ("mode", "dry_run", "semantic_initialization"):
            self.assertNotIn(init_only_field, payload)

if __name__ == "__main__":
    unittest.main()
