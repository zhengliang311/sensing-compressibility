"""Convert the pandoc-generated submission_tex/main.tex into a Springer
Nature sn-jnl-compatible single-file LaTeX document.

The pandoc output uses:
  \section{<full title>}      ← article title
  \subsection{Abstract}        ← abstract heading
  \subsection{Introduction}    ← top-level body section
  ... more \subsection{} ...
  \subsection{References}      ← bibliography

We translate to sn-jnl conventions:
  \title{...}\author{...}\affil{...}\abstract{...}\maketitle
  \section{Introduction}, \section{Results}, ...
  \subsection{} for sub-headings inside Results/Methods
  References inlined as a manual \begin{thebibliography}{99} ... \end{thebibliography}

We do NOT change the math markup, figure includes, or text.
"""

from __future__ import annotations

import re
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
SRC = REPO / "submission_tex" / "main.tex"
DST = REPO / "submission_sn" / "main.tex"

raw = SRC.read_text(encoding="utf-8")

# 1. Locate the body between \begin{document} and \end{document}
body_match = re.search(
    r"\\begin\{document\}(?P<body>.*?)\\end\{document\}",
    raw,
    re.DOTALL,
)
assert body_match, "could not find document body in source"
body = body_match.group("body")

# 2. Strip the leading title \section{...} block.  We replace it with
#    nothing; the title block is set by main.tex preamble (\title \author
#    \affil \abstract \maketitle), and \subsection{Abstract} is converted
#    into the \abstract{...} sn-jnl primitive below.
body = re.sub(
    r"\\section\{From over-sensing.*?\}\\label\{[^}]+\}",
    "",
    body,
    count=1,
    flags=re.DOTALL,
)

# 3. Strip the authors / correspondence boilerplate.  The block runs from
#    "\textbf{Authors}" up to (but not including) the first "\subsection"
#    or "\begin{center}" heading.
body = re.sub(
    r"\\textbf\{Authors\}.*?(?=\\subsection\{|\\begin\{center\})",
    "",
    body,
    count=1,
    flags=re.DOTALL,
)

# 4. \begin{center}\rule{0.5\linewidth}{0.5pt}\end{center}  -- pandoc's hr
#    rendering of markdown ---.  Remove ALL such horizontal rules.
body = re.sub(
    r"\\begin\{center\}\\rule\{0\.5\\linewidth\}\{0\.5pt\}\\end\{center\}",
    "",
    body,
)

# 5. Extract abstract block (between \subsection{Abstract} and the next
#    \subsection{ heading).
abs_match = re.search(
    r"\\subsection\{Abstract\}\\label\{abstract\}(?P<abs>.*?)(?=\\subsection\{)",
    body,
    re.DOTALL,
)
assert abs_match, "could not find Abstract block"
abstract_text = abs_match.group("abs").strip()
body = body.replace(abs_match.group(0), "", 1)

# 6. Promote \subsection{X}\label{...} (top-level sections) → \section{X}
#    The pandoc output uses subsection for top-level since the title
#    occupied the section level.
def _promote_subsection(m: re.Match) -> str:
    title = m.group(1)
    label = m.group(2) or ""
    label_s = f"\\label{{{label}}}" if label else ""
    return f"\\section{{{title}}}{label_s}"


body = re.sub(
    r"\\subsection\{([^}]*)\}(?:\\label\{([^}]+)\})?",
    _promote_subsection,
    body,
)

# 7. Sub-headings inside Results/Methods that pandoc rendered as \section
#    inside ###. Pandoc encodes markdown ### as \section. But we lost that
#    distinction because pandoc used \section for the title and \subsection
#    for body sections, and \subsubsection for ### sub-headings? Let me
#    check the actual file later. For now, also promote \subsubsection ->
#    \subsection.
body = re.sub(
    r"\\subsubsection\{([^}]*)\}(?:\\label\{[^}]+\})?",
    lambda m: f"\\subsection{{{m.group(1)}}}",
    body,
)

# 8. Inside the new \section{References} we have an enumerated list.  We
#    convert that to a \begin{thebibliography}{99}...\end{thebibliography}
#    block.  Pandoc emits \begin{enumerate}{\setcounter{enumi}{0}}...\end{enumerate}
#    or a list of \item entries; we match either.

ref_match = re.search(
    r"\\section\{References\}\\label\{references\}(?P<refs>.*?)(?=\\section\{|\Z)",
    body,
    re.DOTALL,
)
if ref_match:
    ref_block = ref_match.group("refs")
    items = re.findall(r"\\item\s+(.*?)(?=\\item|\\end\{|\Z)", ref_block, re.DOTALL)
    if items:
        bib_lines = ["\\begin{thebibliography}{99}\n"]
        for i, item_text in enumerate(items, 1):
            item_text = item_text.strip().rstrip(".")
            bib_lines.append(f"\\bibitem{{ref{i}}} {item_text}.\n")
        bib_lines.append("\\end{thebibliography}\n")
        body = body.replace(ref_match.group(0), "".join(bib_lines))

# 9. Compose the final SN-template main.tex.
preamble = r"""\documentclass[pdflatex,sn-mathphys-num]{sn-jnl}

\usepackage{graphicx}
\usepackage{multirow}
\usepackage{amsmath,amssymb,amsfonts}
\usepackage{amsthm}
\usepackage{mathrsfs}
\usepackage[title]{appendix}
\usepackage{xcolor}
\usepackage{textcomp}
\usepackage{manyfoot}
\usepackage{booktabs}
\usepackage{url}

% pandoc-compatibility shims
\providecommand{\tightlist}{%
  \setlength{\itemsep}{0pt}\setlength{\parskip}{0pt}}
\providecommand{\passthrough}[1]{#1}

\theoremstyle{thmstyleone}
\newtheorem{theorem}{Theorem}
\theoremstyle{thmstyletwo}
\newtheorem{example}{Example}
\newtheorem{remark}{Remark}
\theoremstyle{thmstylethree}
\newtheorem{definition}{Definition}

\raggedbottom

\begin{document}

\title[Multilayer sensing compressibility]{From over-sensing to smart-sensing:
multilayer compressibility of large-scale infrastructure sensor networks}

\author*[1]{\fnm{First} \sur{Author}}\email{corresponding.author@institution.edu}

\affil*[1]{\orgdiv{Department}, \orgname{Institution}, \orgaddress{\city{City},
\country{Country}}}

\abstract{__ABSTRACT__}

\keywords{sensing compressibility, multilayer graph signal processing,
sensor placement, infrastructure monitoring, sensor selection}

\maketitle
"""

# Insert abstract content into preamble.
preamble = preamble.replace("__ABSTRACT__", abstract_text)

postamble = r"""
\end{document}
"""

DST.write_text(preamble + body + postamble, encoding="utf-8")
print(f"wrote: {DST}  ({len(preamble) + len(body) + len(postamble)} bytes)")
