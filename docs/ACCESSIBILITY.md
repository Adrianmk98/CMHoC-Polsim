# Accessibility Fix Summary — CMHoC Polsim

**Date:** 2026-12-11

## Why we did this
Website that don't meet accessibility rule (WCAG 2.1 AA) can get sued under ADA. Courts use WCAG as the stand-in rule even tho no exact law name it. We scan the site, found real problem, fixed most.

## What we fixed

**Form labels (38 template files)**
Label and input wasn't tied together — screen reader couldn't tell what a field was for. Added matching `id`/`for` pair everywhere, or added missing label where none existed at all.

**Icon-only buttons (base.html + a few others)**
Nav toggle, close button, notification bell — all icon, no text. Added `aria-label` so screen reader say what they do.

**Skip-to-content link**
Keyboard user had to tab through whole nav every page. Added link to jump straight to content.

**Heading order**
Homepage skipped a heading level (h4 straight to h6). Fixed to proper order.

**Dead footer link**
"Rules", "Procedures", "Help" went nowhere (`href="#"`). Changed to plain text "(coming soon)" instead of broken link.

**Color contrast**
- Purple info-banner at top of every page failed contrast rule at one end of its gradient (3.66:1, need 4.5:1). Swapped to one solid color that passes everywhere (8.9:1).
- Party badges always show white text on an admin-picked color — nothing stopped picking a too-light color. Added real contrast math to the party form, rejects any color that'd make text unreadable. Also fixed the model's own default color, which failed the same check.

**Dynamic content**
Notification bell count updates by JavaScript — screen reader wouldn't hear it change. Added `aria-live` so it announce.

**Table headers (21 files)**
Data tables (audit log, scores, election results, etc) didn't mark which cell is a header. Added `scope="col"`/`scope="row"` so screen reader can navigate by column/row.

**Form error messages (15 templates + 6 forms.py files)**
When a form field failed validation, the error text wasn't tied to the field. Added `aria-describedby` + `aria-invalid` so screen reader hear the error, not just see red text.

**Rich text editor (press release form)**
Quill editor toolbar was all icon, no name — fixed with `aria-label` on every button. Editing area got proper `role="textbox"`. Added a **"Switch to plain text editor"** button as backup, since contenteditable boxes are hit-or-miss for screen reader even with ARIA.

**Bonus — two real bugs, not accessibility, found by accident**
`compare_elections.html` was crashing (500 error) from a missing template tag load. Fixed, confirmed page load now.

## What's still open (didn't do, need a real human check)
- Manual screen reader test on the whole site — I can write correct code but can't hear if it actually feels right.
- `robots.txt` added for AI crawler, but real block need Cloudflare's own "Block AI Scrapers" toggle (your account, I can't flip it).
- Stale `nginx.conf` in repo not wired into deploy — left alone, your call if you want it cleaned up or deleted.
- No accessibility statement page on the site yet (recommended in first scan, still true).

## Bottom line
Fixed the stuff a lawyer's auto-scanner actually catch first — unlabeled form field, missing alt/aria, bad contrast, dead link, broken table structure. Site in much better shape now. Biggest open risk left is just: nobody's tested it with a real screen reader yet.
