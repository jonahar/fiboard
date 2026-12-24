import { describe, expect, it } from "vitest";
import { scrollOptionIntoView } from "./scroll-option";

function fakeList(scrollTop: number, clientHeight: number, optionTop: number, optionHeight = 30) {
  const option = { offsetTop: optionTop, offsetHeight: optionHeight };
  return {
    scrollTop,
    clientHeight,
    querySelector: () => option,
  } as unknown as HTMLUListElement;
}

describe("scrollOptionIntoView", () => {
  it("scrolls the list down when the option is below the visible area", () => {
    const list = fakeList(0, 100, 150);
    scrollOptionIntoView(list, 5);
    expect(list.scrollTop).toBe(80);
  });

  it("scrolls the list up when the option is above the visible area", () => {
    const list = fakeList(200, 100, 40);
    scrollOptionIntoView(list, 1);
    expect(list.scrollTop).toBe(40);
  });

  it("leaves scrollTop alone when the option is already visible", () => {
    const list = fakeList(50, 100, 80);
    scrollOptionIntoView(list, 2);
    expect(list.scrollTop).toBe(50);
  });

  it("tolerates a missing list or option", () => {
    expect(() => scrollOptionIntoView(null, 0)).not.toThrow();
    const empty = { querySelector: () => null } as unknown as HTMLUListElement;
    expect(() => scrollOptionIntoView(empty, 0)).not.toThrow();
  });
});
