// Data layer. Everything the app saves goes through these functions.
// Connected to Demo: papers and questions are saved in the shared Demo database (/api/paper-studio/store).
// The rest of the app only uses this exported interface.
//
// Question {
//   id, subject, chapter, type: "MCQ" | "NUMERICAL",
//   text,                       // question text, maths as $LaTeX$
//   images: [Figure],           // diagrams under the question text
//   options: [{ text, images: [Figure] }],   // 4 options (MCQ)
//   answer: [0..3],             // correct option index(es) in the BASE order
//   numAnswer: "",              // NUMERICAL answer
//   solution, solutionImages: [Figure],
//   lockOptions: false,         // true = never shuffle this question's options
//   createdAt
// }
// Figure { src (data URL or URL), width (% of column, default 70),
//          labels: [{ x, y (% of image), text, size (px), cover (white box behind) }] }
//
// Paper {
//   id, name, header: { collegeName, subTitle, examTitle, subject, className, time,
//                       maxMarks, instructions: [string], logo, date },
//   settings: { columns: 1|2, fontSize, optionLabels: "(1)"|"(a)"|"(A)",
//               shuffleOptions: true, duplexPad: true },
//   questionIds: [id],          // Set A order = the base paper
//   sets: { A: { order: [id], opt: { [id]: [perm] } }, B: ..., ... H },
//   seed, updatedAt
// }

const API = "/api/paper-studio/store";

async function call(path, opts) {
  const r = await fetch(API + path, opts);
  if (!r.ok) {
    const d = await r.json().catch(() => ({}));
    throw new Error(d.error || d.detail || `Request failed (${r.status})`);
  }
  return r.json();
}
const put = (kind, doc) => call(`/${kind}/${encodeURIComponent(doc.id)}`, {
  method: "PUT", headers: { "Content-Type": "application/json" }, body: JSON.stringify(doc),
}).then(() => doc);

export const uid = (p = "q") => `${p}_${Date.now().toString(36)}${Math.random().toString(36).slice(2, 7)}`;

export const listQuestions = () => call("/questions");
export const getQuestion = (id) => call(`/questions/${encodeURIComponent(id)}`);
export const saveQuestion = (q) => put("questions", q);
export const deleteQuestion = (id) => call(`/questions/${encodeURIComponent(id)}`, { method: "DELETE" });

export const listPapers = () => call("/papers");
export const getPaper = (id) => call(`/papers/${encodeURIComponent(id)}`);
export const savePaper = (p) => { p.updatedAt = Date.now(); return put("papers", p); };
export const deletePaper = (id) => call(`/papers/${encodeURIComponent(id)}`, { method: "DELETE" });

export async function getQuestionsByIds(ids) {
  const all = await listQuestions();
  const map = new Map(all.map((q) => [q.id, q]));
  return ids.map((id) => map.get(id)).filter(Boolean);
}

// Question documents (e.g. "2023 NEET WORKSHOP") - shared like papers and questions
export const listDocuments = () => call("/documents");
export const saveDocument = (d) => put("documents", d);
export const deleteDocument = (id) => call(`/documents/${encodeURIComponent(id)}`, { method: "DELETE" });
