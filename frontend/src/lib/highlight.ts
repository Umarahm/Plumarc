export type Segment = { text: string; marked: boolean };

/** Splits text so the quoted parts can be marked. Quotes may overlap or repeat. */
export function highlight(content: string, quotes: string[]): Segment[] {
  const ranges = quotes
    .map((quote) => [content.indexOf(quote), quote.length] as const)
    .filter(([start, length]) => start >= 0 && length > 0)
    .map(([start, length]) => [start, start + length])
    .sort((a, b) => a[0] - b[0]);

  const segments: Segment[] = [];
  let done = 0;
  for (const [start, end] of ranges) {
    if (end <= done) continue;
    const from = Math.max(start, done);
    const last = segments.at(-1);
    if (from > done) segments.push({ text: content.slice(done, from), marked: false });
    else if (last?.marked) {
      // Touches the previous mark: extend it.
      last.text += content.slice(from, end);
      done = end;
      continue;
    }
    segments.push({ text: content.slice(from, end), marked: true });
    done = end;
  }
  if (done < content.length) segments.push({ text: content.slice(done), marked: false });
  return segments;
}
