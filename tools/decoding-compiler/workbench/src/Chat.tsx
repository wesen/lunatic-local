export function Diff({ before, after }: { before: string; after: string }) {
  return (
    <pre className="diff">
      {diffLines(before, after).map(([mark, line], j) => (
        <div key={j} className={mark === "+" ? "add" : mark === "-" ? "del" : ""}>
          {mark} {line}
        </div>
      ))}
    </pre>
  )
}
