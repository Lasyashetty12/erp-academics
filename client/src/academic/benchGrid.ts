// Benches are numbered down each column: bench 1 is at the front of the first column, bench 2 behind it, and so on;
// the next column carries on from there. (Row 0 is the row nearest the board.)
export const benchAt = (index: number, benches: number, cols: number) => {
  const rows = Math.max(1, Math.ceil(benches / Math.max(1, cols)));
  return { row: index % rows, col: Math.floor(index / rows), rows };
};
