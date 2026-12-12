# Night Desk — design direction

Inspired by the warmth and craft of Archil's Holiday Hackathon page (serif display type, glowing
dark stage, paper-like cards, one coral accent), but original: Night Desk is the *quiet night shift*,
so the stage is a desk lamp in a dark room and the product is the paper **morning brief** left on it.
No Archil logo, no tree/gift art, no copied assets.

## Concept
"The lamp stays on. The disk remembers." Dark ink stage with a warm lamp glow → a cream paper brief
slides into the light. Every claim on the paper has a small stamped evidence tag (file:line + hash).

## Tokens
- ink:        #14110f  (stage)      ink-2: #1e1918 (panels)    line: #2e2725
- paper:      #f6f0e4  (brief)      paper-ink: #1f1b1a         paper-line: #e3d9c6
- lamp-gold:  #e8b85a → #f7dc9a (display gradient, glow)
- coral:      #ca5551  (accent: changes, stamps, links)
- verified:   #5f8f6a  (evidence resolves)   dropped: #a24441 (claim failed verification)
- muted: #8a817e
## Type
- Display: Instrument Serif (italic for emphasis words) — big, tight tracking (-0.03em)
- UI/body: Helvetica Neue / system sans;  Evidence & numbers: ui-monospace (tabular-nums)
- Handwritten margin notes (sparingly): Caveat — used only for honest-limit annotations
## Components
1. Hero: "Night Desk" + italic *Nothing changed* / *3 things changed* line, run clock, ticker count.
2. Brief paper: sections per ticker; bullet = claim + evidence stamp. Hover stamp → shows file, line, sha256.
3. Silence card: "No changes. Verified against 20 dossiers." — silence is a result, designed as one.
4. Revision trail: tiny step-line chart of consensus EPS per snapshot day (real data only).
5. Surprise strip: last 8 quarters as dots with n shown; never a single-point forecast.
6. Verifier panel: green/red counts; "tamper test" state shows a red dropped claim.
7. Footer: "What breaks without the disk" one-liner + honest limits.
## Rules
- Read-only static page generated from /briefs and /notebook (no backend, no chat).
- No placeholder/fake numbers ever shipped; empty states say what is missing and why.
- Reduced-motion respected; contrast AA on paper and ink.
