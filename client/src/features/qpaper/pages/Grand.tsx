// Previous year papers (one per session) from the qbp-control bank: read-only. Also the Grand tests tab.
import { Link, useParams } from "react-router-dom";
import { api } from "../api/client";
import { useLoad } from "../components/hooks";
import { Html, Loading, PageHead } from "../components/ui";
import { cardHTML, DIFF_LABEL } from "../lib/rich";
import { paths } from "../lib/paths";

/** Boxes, one per exam and year ("JEE · 2026"). */
export function GrandList() {
  const { data, error } = useLoad(() => api.grand(), []);
  const boxes: { exam: string; year: string; series: number; questions: number }[] = [];
  for (const g of data ?? []) {
    let b = boxes.find((x) => x.exam === g.exam && x.year === g.year);
    if (!b) boxes.push((b = { exam: g.exam ?? "", year: g.year ?? "", series: 0, questions: 0 }));
    b.series += 1;
    b.questions += g.count;
  }
  return (
    <>
      <PageHead title="Previous year papers" sub="Read-only papers from the question bank. Pick an exam and year to see its series." />
      {!data ? <Loading error={error} /> : !boxes.length ? <div className="qp-card qp-empty">There are no previous year papers.</div> : (
        <div className="qp-choices" data-testid="grand-years">
          {boxes.map((b) => (
            <Link className="qp-choice" key={`${b.exam}|${b.year}`} to={paths.grandYear(b.exam, b.year)} data-testid="grand-year">
              <b>{b.exam} · {b.year}</b>
              <span className="qp-muted">{b.series} series · {b.questions} questions</span>
            </Link>
          ))}
        </div>
      )}
    </>
  );
}

/** The series of one exam and year; a series opens its paper. */
export function GrandYear() {
  const { exam = "", year = "" } = useParams();
  const { data, error } = useLoad(() => api.grand(), []);
  const items = (data ?? []).filter((g) => g.exam === exam && g.year === year);
  return (
    <>
      <PageHead title={`${exam} · ${year}`} sub="Pick a series to open its paper.">
        <Link className="qp-btn" to={paths.grand()}>Back</Link>
      </PageHead>
      {!data ? <Loading error={error} /> : !items.length ? <div className="qp-card qp-empty">No series found.</div> : (
        <div className="qp-list">
          {items.map((g) => (
            <Link className="qp-card qp-paper-item qp-linkcard" key={g.n} to={paths.grandPaper(g.n)} data-testid="grand-item">
              <div><h2>{g.series}</h2><div className="qp-muted qp-small">{g.exam} · {g.year}</div></div>
              <div className="qp-small">{g.count} questions · {g.subjects.join(", ")}</div>
              <span className="qp-btn qp-primary">Open</span>
            </Link>
          ))}
        </div>
      )}
    </>
  );
}

export function GrandView() {
  const n = Number(useParams().n);
  const { data: g, error } = useLoad(() => api.grandPaper(n), [n]);
  if (!g) return <Loading error={error} />;
  return (
    <>
      <PageHead title={g.title} sub={`${g.exam} · ${g.year} · ${g.series} · ${g.count} questions · read-only`}>
        <Link className="qp-btn" to={g.exam ? paths.grandYear(g.exam, g.year ?? "") : paths.grand()}>Back</Link>
      </PageHead>
      <div className="qp-qlist" data-testid="grand-questions">
        {(g.questions ?? []).map((q, i) => (
          <div className="qp-qcard" key={q.key}>
            <div className="qp-meta"><b>Q{i + 1}.</b><span className="qp-badge">{q.subject}</span>
              {q.difficulty && <span className="qp-badge">{DIFF_LABEL[q.difficulty]}</span>}
              {q.kind === "invalid" && <span className="qp-badge qp-warn">not usable: {q.invalidReason}</span>}</div>
            <Html html={cardHTML(q)} />
          </div>
        ))}
      </div>
    </>
  );
}

/** Grand tests: its own tab, apart from the previous year papers. Nothing is stored for it yet. */
export function GrandTests() {
  return (
    <>
      <PageHead title="Grand tests" sub="Full-length grand tests for your students." />
      <div className="qp-card qp-empty">No grand tests have been added yet.</div>
    </>
  );
}
