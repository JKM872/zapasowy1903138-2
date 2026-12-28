// ============================================================================
// SportCustomIcons – Crisp inline SVG glyphs for sports lacking Material icons
// ============================================================================
import type { IconBaseProps } from 'react-icons'

function svgProps(props: IconBaseProps) {
  const { size = '1em', className, title, ...rest } = props
  return {
    width: size,
    height: size,
    viewBox: '0 0 24 24',
    fill: 'none',
    className,
    xmlns: 'http://www.w3.org/2000/svg',
    ...rest,
    title,
  }
}

/** Concentric dartboard with a dart hitting the bullseye. */
export function DartsIcon(props: IconBaseProps) {
  const { title, ...rest } = svgProps(props)
  return (
    <svg {...rest}>
      {title ? <title>{title}</title> : null}
      <circle cx="11" cy="13" r="8.5" stroke="currentColor" strokeWidth="1.9" />
      <circle cx="11" cy="13" r="4.8" stroke="currentColor" strokeWidth="1.6" />
      <circle cx="11" cy="13" r="1.8" fill="currentColor" />
      <path d="M11.6 12.4L19.5 4.5" stroke="currentColor" strokeWidth="2" strokeLinecap="round" />
      <path d="M16.5 4.5H19.5V7.5" stroke="currentColor" strokeWidth="1.9" strokeLinecap="round" strokeLinejoin="round" />
      <path d="M19.5 4.5L21.5 2.5" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" />
    </svg>
  )
}

/** Iconic perforated floorball sphere with symmetrical air holes. */
export function FloorballIcon(props: IconBaseProps) {
  const { title, ...rest } = svgProps(props)
  return (
    <svg {...rest}>
      {title ? <title>{title}</title> : null}
      <circle cx="12" cy="12" r="9" stroke="currentColor" strokeWidth="2" />
      <circle cx="12" cy="8" r="1.35" fill="currentColor" />
      <circle cx="8.5" cy="11.2" r="1.35" fill="currentColor" />
      <circle cx="15.5" cy="11.2" r="1.35" fill="currentColor" />
      <circle cx="12" cy="12.2" r="1.35" fill="currentColor" />
      <circle cx="9.2" cy="15.6" r="1.35" fill="currentColor" />
      <circle cx="14.8" cy="15.6" r="1.35" fill="currentColor" />
    </svg>
  )
}

/** Curved J-shaped bandy stick with a small bandy ball (distinct from ice hockey). */
export function BandyIcon(props: IconBaseProps) {
  const { title, ...rest } = svgProps(props)
  return (
    <svg {...rest}>
      {title ? <title>{title}</title> : null}
      <path
        d="M17.5 3.5L9.4 17.5C8.6 18.9 7.1 19.6 5.6 19.3C4.4 19 3.6 18 3.6 16.8"
        stroke="currentColor"
        strokeWidth="2.3"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
      <circle cx="16.5" cy="17.5" r="2.7" fill="currentColor" />
    </svg>
  )
}

/** Indoor futsal ball with central pentagon & subtle court arc. */
export function FutsalIcon(props: IconBaseProps) {
  const { title, ...rest } = svgProps(props)
  return (
    <svg {...rest}>
      {title ? <title>{title}</title> : null}
      <circle cx="12" cy="12" r="8.8" stroke="currentColor" strokeWidth="1.9" />
      <path
        d="M12 7.8L15.1 10L13.9 13.7H10.1L8.9 10L12 7.8Z"
        fill="currentColor"
      />
      <path d="M5.5 18.2C7.4 16.4 9.6 15.5 12 15.5C14.4 15.5 16.6 16.4 18.5 18.2" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" />
    </svg>
  )
}

/** Minimalist badminton shuttlecock silhouette. */
export function BadmintonIcon(props: IconBaseProps) {
  const { title, ...rest } = svgProps(props)
  return (
    <svg {...rest}>
      {title ? <title>{title}</title> : null}
      <path
        d="M12 14.5L7.2 5.2L10.3 4.2L12 11.2L13.7 4.2L16.8 5.2L12 14.5Z"
        stroke="currentColor"
        strokeWidth="1.6"
        strokeLinejoin="round"
      />
      <path d="M8.5 8.5H15.5" stroke="currentColor" strokeWidth="1.4" strokeLinecap="round" />
      <path
        d="M9.6 16.4C9.6 15.1 10.7 14 12 14C13.3 14 14.4 15.1 14.4 16.4V17.4C14.4 18.8 13.3 20 12 20C10.7 20 9.6 18.8 9.6 17.4V16.4Z"
        fill="currentColor"
      />
    </svg>
  )
}

/** Three-ball snooker triangle / cue ball cluster. */
export function SnookerIcon(props: IconBaseProps) {
  const { title, ...rest } = svgProps(props)
  return (
    <svg {...rest}>
      {title ? <title>{title}</title> : null}
      <circle cx="12" cy="7.5" r="3.2" fill="currentColor" />
      <circle cx="7.9" cy="15.2" r="3.2" stroke="currentColor" strokeWidth="2" />
      <circle cx="16.1" cy="15.2" r="3.2" stroke="currentColor" strokeWidth="2" />
    </svg>
  )
}

/** Field hockey curved stick and ball. */
export function FieldHockeyIcon(props: IconBaseProps) {
  const { title, ...rest } = svgProps(props)
  return (
    <svg {...rest}>
      {title ? <title>{title}</title> : null}
      <path
        d="M15.8 3.5V15.4C15.8 17.9 13.9 19.7 11.4 19.7C9.4 19.7 7.8 18.4 7.3 16.6"
        stroke="currentColor"
        strokeWidth="2.4"
        strokeLinecap="round"
      />
      <circle cx="18.2" cy="17.8" r="2.2" fill="currentColor" />
    </svg>
  )
}
