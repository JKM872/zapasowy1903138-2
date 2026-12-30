import type { Metadata } from 'next'

export const metadata: Metadata = {
  title: 'Grade A Exclusive Picks & Odds Analysis | PicklyPro',
  description:
    'Exclusive high-conviction Grade A picks paired with Open → 08:00 → 15:00 → Live odds checkpoints, fair no-vig pricing, automated movement cause analysis, and squad impact.',
  alternates: { canonical: 'https://picklypro.com/grade-a' },
}

export default function GradeALayout({ children }: { children: React.ReactNode }) {
  return children
}
