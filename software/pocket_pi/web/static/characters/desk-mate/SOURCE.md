# Desk Mate renderer source

These files are the original Git blobs from Desk Mate commit
`91dcd2fbd71ce93c349475621f3072604ff6adf5`. The Pocket web wheel includes
them for the separate Desk Mate exhibit. [Desk Mate source commit](https://github.com/hh00oo/desk-mate/tree/91dcd2fbd71ce93c349475621f3072604ff6adf5/static)

| Original path | SHA-256 |
| --- | --- |
| `static/character-stage.mjs` | `d713a941c3a5bda3f36877c7fc8d16a48a67dd82fe84e6049cf7dc54d77c4c04` |
| `static/character-model.mjs` | `f5a3992504144ae9543248fe50f3471bb1fd083e2e06195f40daf66eb0126fc4` |
| `static/winter-tree.mjs` | `d7560b4ee7e864524327cb1b6129b4efc733d84806fb0798d64f1a2d435b8832` |

`character-stage.mjs` imports `character-model.mjs?v=studio` and
`winter-tree.mjs`. The exhibit host supplies its own controls and contains each
instance in an iframe. The three modules use browser Canvas and DOM APIs.
