import { render, screen } from "@testing-library/react";
import Markdown, { normalizeMath } from "@/components/Markdown";

test("renders headings, lists, tables, code blocks with copy, and LaTeX", () => {
  const md = "# Title\n\n- a\n- b\n\n| x | y |\n|---|---|\n| 1 | 2 |\n\n```python\nprint('hi')\n```\n\nInline $a^2+b^2=c^2$ and\n\n$$\\int_0^1 x\\,dx = \\tfrac12$$";
  const { container } = render(<Markdown text={md} />);
  expect(screen.getByRole("heading", { name: "Title" })).toBeInTheDocument();
  expect(container.querySelectorAll("li")).toHaveLength(2);
  expect(container.querySelector("table")).toBeInTheDocument();
  expect(container.querySelector(".table-wrap")).toBeInTheDocument();
  expect(screen.getByRole("button", { name: "Copy" })).toBeInTheDocument();
  expect(container.querySelector("code.language-python")).toBeInTheDocument();
  expect(container.querySelectorAll(".katex").length).toBeGreaterThanOrEqual(2);
  expect(container.querySelector(".katex-display")).toBeInTheDocument();
});

test("does not render raw HTML or remote images; links open safely", () => {
  const { container } = render(<Markdown text={'<script>alert(1)</script><img src="https://evil.test/p.png">\n\n![pixel](https://evil.test/t.png)\n\n[site](https://example.com) [bad](javascript:alert(1))'} />);
  expect(container.querySelector("script")).toBeNull();
  expect(container.querySelector("img")).toBeNull();
  const link = screen.getByRole("link", { name: "site" });
  expect(link).toHaveAttribute("target", "_blank");
  expect(link.getAttribute("rel")).toContain("noopener");
  const bad = container.querySelector('a[href^="javascript"]');
  expect(bad).toBeNull();
});

test("invalid LaTeX does not crash rendering", () => {
  const { container } = render(<Markdown text={"Broken $\\frac{1$ still shows"} />);
  expect(container.textContent).toContain("still shows");
});

test("normalises \\[ \\], \\( \\) and one-line $$ into display/inline math but leaves code alone", () => {
  expect(normalizeMath("a \\(x^2\\) b")).toBe("a $x^2$ b");
  expect(normalizeMath("\\[E=mc^2\\]")).toContain("$$\nE=mc^2\n$$");
  expect(normalizeMath("$$y=1$$")).toBe("$$\ny=1\n$$");
  const code = "```\n$$y=1$$ \\(z\\)\n```";
  expect(normalizeMath(code)).toBe(code);
  const { container } = render(<Markdown text={"Energy: \\[E=mc^2\\]\n\n$$F=ma$$"} />);
  expect(container.querySelectorAll(".katex-display")).toHaveLength(2);
});
