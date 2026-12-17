import Landing from "@/components/Landing";

export const metadata = {
  title: { absolute: "CiteHandoff AI — Customer support with cited answers" },
  description: "Answer from approved sources, hand uncertain questions to a person and collect confirmed leads.",
  robots: { index: true, follow: true },
};

export default function Home() {
  return <Landing />;
}
