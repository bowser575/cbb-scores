/**
 * While a page slides in, the browser gives every tap to the picture of the page
 * instead of the page, so a quick second tap would do nothing. A press ends the
 * slide early and the tap goes to whatever is under it.
 */
export function keepTapsDuringTransitions() {
  const root = document.documentElement
  let cut = false
  const onDown = (e: PointerEvent) => {
    const sliding = e.target === root
      ? document.getAnimations().filter((a) => (a.effect as KeyframeEffect | null)?.pseudoElement?.startsWith('::view-transition'))
      : []
    cut = sliding.length > 0
    for (const a of sliding) a.finish()
  }
  const onClick = (e: MouseEvent) => {
    if (!cut || e.target !== root) return
    cut = false
    // The page takes taps again a frame after the slide ends.
    requestAnimationFrame(() => requestAnimationFrame(() => {
      document.elementFromPoint(e.clientX, e.clientY)?.closest<HTMLElement>('a, button')?.click()
    }))
  }
  window.addEventListener('pointerdown', onDown, true)
  window.addEventListener('click', onClick, true)
  return () => {
    window.removeEventListener('pointerdown', onDown, true)
    window.removeEventListener('click', onClick, true)
  }
}
