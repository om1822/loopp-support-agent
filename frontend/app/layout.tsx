import type { Metadata } from "next";
export const metadata: Metadata = {
  title: "Loopp Support AI Agent",
  description: "Fullstack customer-support AI agent: RAG over support policies, LangGraph tool chain, confidence-gated escalation, live observability.",
};
export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en">
      <body style={{ fontFamily: "system-ui, -apple-system, 'Segoe UI', sans-serif", margin: 0, background: "#f4f6fb" }}>
        {children}
      </body>
    </html>
  );
}
