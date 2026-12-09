import Link from 'next/link'

export interface MethodologyFaq {
  question: string
  answer: string
}

export interface MethodologyLink {
  href: string
  label: string
}

interface SeoMethodologySectionProps {
  title: string
  intro: string
  highlights: { heading: string; body: string }[]
  faqs: MethodologyFaq[]
  links?: MethodologyLink[]
}

const DEFAULT_LINKS: MethodologyLink[] = [
  { href: '/top', label: 'Top Picks' },
  { href: '/totals', label: 'Lines & Totals' },
  { href: '/dropping-odds', label: 'Dropping Odds' },
  { href: '/fan-favourites', label: 'Fan Favourites' },
  { href: '/analysis', label: 'Match Analysis' },
  { href: '/stats', label: 'Public Stats' },
  { href: '/how-to-use', label: 'How to Use' },
  { href: '/about', label: 'About PicklyPro' },
]

export function SeoMethodologySection({
  title,
  intro,
  highlights,
  faqs,
  links = DEFAULT_LINKS,
}: SeoMethodologySectionProps) {
  const faqSchema = {
    '@context': 'https://schema.org',
    '@type': 'FAQPage',
    mainEntity: faqs.map((item) => ({
      '@type': 'Question',
      name: item.question,
      acceptedAnswer: {
        '@type': 'Answer',
        text: item.answer,
      },
    })),
  }

  return (
    <section
      aria-label={title}
      className="mt-8 rounded-xl border border-border/70 bg-card/60 p-5 space-y-5"
    >
      <div className="space-y-2">
        <h2 className="text-base font-bold tracking-tight text-foreground sm:text-lg">
          {title}
        </h2>
        <p className="text-xs leading-relaxed text-muted-foreground sm:text-sm">
          {intro}
        </p>
      </div>

      {highlights.length > 0 && (
        <div className="grid gap-4 md:grid-cols-2">
          {highlights.map((item) => (
            <div key={item.heading} className="space-y-1">
              <h3 className="text-sm font-semibold text-foreground">{item.heading}</h3>
              <p className="text-xs leading-relaxed text-muted-foreground">{item.body}</p>
            </div>
          ))}
        </div>
      )}

      {faqs.length > 0 && (
        <div className="space-y-3 border-t border-border/60 pt-4">
          <h3 className="text-sm font-semibold text-foreground">Frequently Asked Questions</h3>
          <div className="grid gap-3 md:grid-cols-3 text-xs text-muted-foreground">
            {faqs.map((faq) => (
              <div key={faq.question}>
                <p className="font-semibold text-foreground">{faq.question}</p>
                <p className="mt-1 leading-relaxed">{faq.answer}</p>
              </div>
            ))}
          </div>
        </div>
      )}

      <div className="flex flex-wrap gap-2 border-t border-border/60 pt-3 text-xs">
        {links.map((link) => (
          <Link
            key={link.href}
            href={link.href}
            className="rounded-md border border-border px-2.5 py-1 text-muted-foreground transition-colors hover:bg-accent hover:text-foreground"
          >
            {link.label}
          </Link>
        ))}
      </div>

      {faqs.length > 0 && (
        <script
          type="application/ld+json"
          dangerouslySetInnerHTML={{ __html: JSON.stringify(faqSchema) }}
        />
      )}
    </section>
  )
}
