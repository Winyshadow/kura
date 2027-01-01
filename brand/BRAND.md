# K.U.R.A. brand kit

**K.U.R.A.: Keeper of Untold Realms & Adventures**, by Solitary_Samurai. Kura (蔵) is Japanese for storehouse.
Artwork made with ChatGPT; symbol redrawn as a vector and icons sized by Claude, 26 December 2026.

## Which file goes where

| Use | File |
| --- | --- |
| Windows app and installer | `icons/windows/kura.ico` (16 to 256 px) |
| System tray | `icons/tray/kura-tray.ico` (16 to 48 px) |
| Buttons, spinners, small marks | `symbol/kura-symbol-red.svg`; `-white` on busy dark images; `-black` for print |
| GitHub, Discord, Steam uploads | `icons/master/icon-1024.png` (square) or `icon-1024-rounded.png` |
| Phone and web | `icons/android/`, `icons/ios/`, `icons/web/` |
| Loading screen | `art/gate-loading-screen.png`: the two halves slide apart when the app opens |

## Colours

The base is shared by all Solitary_Samurai apps, so K.U.R.A. and Loot Radar look like one family. The accent is K.U.R.A.'s own.

| Name | Value | Use |
| --- | --- | --- |
| Vault red (main accent) | `#F43214` | Main buttons, selected items, progress, the symbol. Put near-black text `#1A0503` on it |
| Blood red (shared) | `#D6323A` | Only the "by solitary_samurai" credit |
| Notice yellow | `#FFC53D` | Only the round ! next to Settings and About when a new version is out. Near-black text `#1A1403` on it |
| Page background (shared) | `#070708` | |
| App shell (shared) | `#0B0B0D` | Top bar, window title bar |
| Raised areas (shared) | `#15141A` | |
| Panels (shared) | `rgba(17, 16, 20, .92)` | |
| Borders (shared) | `rgba(239, 232, 220, .08)`, stronger `.15` | |
| Bone white (shared) | `#EFE8DC` | Text and light marks |
| Secondary text (shared) | `#A9A2AD` | Small text people need to read |
| Error | Not the accent red alone: add an icon or label, so an error never looks like a normal highlight | |

## Fonts and details (shared)

- Headings: Loot Radar Display, from `app/web/fonts/` in the Loot Radar repo. It only has capitals, digits and basic punctuation. Text: Manrope.
- Cut-corner tiles, brush and circuit-line details.
- Page icons: made by ChatGPT, not drawn in code or SVG. If one is missing, tell the owner what's needed.
- `wolf-mask.png`: the owner's maker's mark. Show it small (about 40 px) in Settings, About, next to "by solitary_samurai". Never as an app icon.

## Rules

- Storehouse from 24 px up; symbol for the tray and anywhere the detail would be lost.
- Keep the gap between the roof and the door. Don't stretch, outline or add a glow to the symbol.
- Do a trademark check on the name and mark before a public release.
