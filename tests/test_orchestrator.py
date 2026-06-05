import argparse

from books_extract import layout
from books_extract import orchestrator as O
from books_extract.config import Settings


def settings(**over):
    base = dict(
        force=False, engine="pymupdf", fast=None, provider="claude-cli", model="sonnet",
        map_model=None, reduce_model=None, preset="general", prompt=None, schema=None,
        dry_run=False, only=None, verbose=None,
    )
    base.update(over)
    return Settings.resolve(argparse.Namespace(**base), env={})


def make_pdf(d, name):
    p = d / name
    p.write_bytes(b"%PDF " + name.encode())
    return p


def test_plan_run_new_books(tmp_path, monkeypatch):
    make_pdf(tmp_path, "a.pdf")
    make_pdf(tmp_path, "b.pdf")
    monkeypatch.setattr(O, "is_scanned", lambda *a, **k: False)
    input_dir, jobs = O.plan_run(tmp_path, settings())
    assert input_dir == tmp_path
    assert [j.slug for j in jobs] == ["a", "b"]
    assert all(j.decision.status == "new" for j in jobs)


def test_plan_run_marks_scanned(tmp_path, monkeypatch):
    make_pdf(tmp_path, "scan.pdf")
    monkeypatch.setattr(O, "is_scanned", lambda *a, **k: True)
    _, jobs = O.plan_run(tmp_path, settings())
    assert jobs[0].decision.status == "scanned"
    assert not jobs[0].decision.process


def test_only_filter_excludes_others(tmp_path, monkeypatch):
    make_pdf(tmp_path, "a.pdf")
    make_pdf(tmp_path, "b.pdf")
    monkeypatch.setattr(O, "is_scanned", lambda *a, **k: False)
    _, jobs = O.plan_run(tmp_path, settings(only="a"))
    by = {j.slug: j for j in jobs}
    assert by["a"].decision.process is True
    assert by["b"].decision.process is False
    assert "only" in by["b"].decision.action


def test_single_pdf_path_uses_parent_as_input(tmp_path, monkeypatch):
    p = make_pdf(tmp_path, "solo.pdf")
    monkeypatch.setattr(O, "is_scanned", lambda *a, **k: False)
    input_dir, jobs = O.plan_run(p, settings())
    assert input_dir == tmp_path
    assert len(jobs) == 1 and jobs[0].slug == "solo"


def test_dry_run_does_not_invoke_runner(tmp_path, monkeypatch):
    make_pdf(tmp_path, "a.pdf")
    monkeypatch.setattr(O, "is_scanned", lambda *a, **k: False)

    def boom(*a, **k):
        raise AssertionError("runner must not run in dry-run")

    assert O.run(tmp_path, settings(dry_run=True), runner=boom) == 0


def test_run_processes_pending_and_regens_summary(tmp_path, monkeypatch):
    make_pdf(tmp_path, "a.pdf")
    monkeypatch.setattr(O, "is_scanned", lambda *a, **k: False)

    def fake_runner(job, input_dir, s, ui):
        sp = layout.summary_md(input_dir, job.slug)
        sp.parent.mkdir(parents=True, exist_ok=True)
        sp.write_text(
            '---\ntitle: "A"\nauthors: "x"\nyear: "2020"\ntags: [t]\n---\n'
            "## TL;DR\n- hi\n\n## Key Ideas\n_None._\n",
            encoding="utf-8",
        )
        return True

    rc = O.run(tmp_path, settings(), runner=fake_runner)
    assert rc == 0
    assert layout.index_md(tmp_path).exists()
    assert "## Index — 1 books" in layout.index_md(tmp_path).read_text(encoding="utf-8")


def test_run_returns_1_on_failure(tmp_path, monkeypatch):
    make_pdf(tmp_path, "a.pdf")
    monkeypatch.setattr(O, "is_scanned", lambda *a, **k: False)
    rc = O.run(tmp_path, settings(), runner=lambda *a, **k: False)
    assert rc == 1


def test_build_argv_forwards_flags(tmp_path):
    make_pdf(tmp_path, "a.pdf")
    _, jobs = O.plan_run(tmp_path, settings(), )  # is_scanned real but pymupdf engine; fine
    # build argv for the (new) job
    job = jobs[0]
    argv = O._build_argv(job, tmp_path, settings())
    assert "-m" in argv and "books_extract.worker" in argv
    assert "--slug" in argv and "a" in argv
    assert "--do-extract" in argv
    assert "--settings" in argv
