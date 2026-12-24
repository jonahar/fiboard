/**
 * Scroll a dropdown list so its highlighted option is visible, without
 * scrolling the page (Element.scrollIntoView would move the whole viewport).
 */
export function scrollOptionIntoView(list: HTMLUListElement | null, highlight: number) {
  const option = list?.querySelector<HTMLElement>(`[data-index="${highlight}"]`);
  if (!list || !option) return;
  const top = option.offsetTop;
  const bottom = top + option.offsetHeight;
  if (top < list.scrollTop) list.scrollTop = top;
  else if (bottom > list.scrollTop + list.clientHeight)
    list.scrollTop = bottom - list.clientHeight;
}
