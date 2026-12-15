/** Stand-in for a page that is built in a later stage of Phase 6. */
export function Placeholder({ title, stage }: { title: string; stage: string }) {
  return (
    <section>
      <h1>{title}</h1>
      <p style={{ color: "var(--ink-2)" }}>Built in Phase {stage}.</p>
    </section>
  );
}
