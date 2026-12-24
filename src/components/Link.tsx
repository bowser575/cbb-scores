import { Link as RouterLink, type LinkProps } from 'react-router-dom'

/** A link to another screen, which slides in where the browser supports it. Going back reverses it. */
export const Link = (props: LinkProps) => <RouterLink viewTransition {...props} />
