# Desk Mate renderer source

These files are the original Git blobs from Desk Mate commit
`91dcd2fbd71ce93c349475621f3072604ff6adf5`. The Pocket web wheel includes
them for its shared character stage. [Desk Mate source commit](https://github.com/hh00oo/desk-mate/tree/91dcd2fbd71ce93c349475621f3072604ff6adf5/static)

| Original path | SHA-256 |
| --- | --- |
| `static/character-stage.mjs` | `d713a941c3a5bda3f36877c7fc8d16a48a67dd82fe84e6049cf7dc54d77c4c04` |
| `static/character-model.mjs` | `f5a3992504144ae9543248fe50f3471bb1fd083e2e06195f40daf66eb0126fc4` |
| `static/winter-tree.mjs` | `d7560b4ee7e864524327cb1b6129b4efc733d84806fb0798d64f1a2d435b8832` |
| `static/character.mjs` | `5c6fcc4bc24af1d028a6a513f6d01ab01fc5d60aa7240fbfec28a3ca11a8ff53` |

`character-stage.mjs` imports `character-model.mjs?v=studio` and
`winter-tree.mjs`. The web stage serves a derived module that exposes the
original snow globe draw function and lets the shared animation setting pause
the Desk Mate model. The source blobs above remain available at their pinned
hashes. The glyph palette and row entry timing in the host come from
`static/desk.css` and `static/character.mjs`.

The shared winter stage uses the original 96×62 sample grid and 7×10 glyph
cells. The source draws scenery in winter mode, with no defined winter
character location. Pocket and Desk Mate characters share new seats beside
the evergreen and inside the snow globe. The evergreen seat follows the
scene yaw and perspective from `winter-tree.mjs`.

The long tree score and star chime come from `music.py`. The short snow globe
score comes from `hardware.py` and the browser gain envelope comes from
`static/desk.mjs`.
