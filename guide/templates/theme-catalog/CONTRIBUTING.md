# Contributing a theme pack

New packs and changes to packs arrive as pull requests. One pull request changes one pack.

## Write the pack

1. Create `packs/<name>/`. The name uses `a-z`, `0-9`, and `-` (2 to 40 characters). `base` and `neutral` are reserved for the packs that ship with cc-guide.
2. Write `intent.yaml`, the backend-neutral description of the look:

   ```yaml
   schema: 1
   description: >
     A warm, quiet look with a dark brown header and coral links.
   scheme: light                    # the scheme `colors` describes: light or dark
   colors:                          # all seven roles are required
     header_background: "#2b1d1a"
     header_text: "#ffffff"
     accent: "#a83a26"              # links and other highlights
     rule: none                     # the line under the header: none, or {color: "#rrggbb", width: 1..8}
     page_background: "#ffffff"
     text: "#1f1a18"
     surface: "#f6f1ee"             # sidebar and code blocks
   alternate: {}                    # optional: the seven roles of the second scheme
   fonts:                           # all three are required
     heading: &font
       family: Karla
       license: fonts/Karla-OFL.txt
       files:
         - {file: fonts/Karla-VF.woff2, weight: [200, 800], style: normal}
     body: *font
     code: *font
   ```

3. Write `pack.yaml`:

   ```yaml
   schema: 1
   name: ember
   title: Ember
   description: Warm dark header with a coral accent.
   version: 1.0.0
   author: Jane Doe
   license: Apache-2.0 AND OFL-1.1    # covers the pack and every font in it
   backends:
     antora: {contract: 1, variant: native, preview: previews/antora.png}
     mkdocs: {contract: 1, variant: mapped, preview: previews/mkdocs.png}
   ```

   Name every backend you support and have looked at:

   - `native`: you ship `variants/<backend>/theme.yaml`, a project theme in the options of that backend.
   - `mapped`: cc-guide maps your design intent, and the mapping sets every option.
   - `drafted`: the mapping leaves an option open, mostly because a color pair is hard to read. The author of a guide fills it with a preview. You have tried it and the result works.

   A backend you do not name can still use your pack through the mapping.
4. Put the fonts into `fonts/`, each with its license file next to it. Only fonts whose license allows redistribution are accepted. A font under the SIL Open Font License with a Reserved Font Name must be renamed when you subset or change it.
5. Add one preview image per backend, about 640 by 400 pixels and at most 2 MB, without logos or names you do not own. An SVG preview must not refer to other files.

The options of every backend, the format of a project theme, and the rules for its files are described in cc-guide's [themes.md](https://github.com/rhuss/cc-guide/blob/main/guide/docs/themes.md).

## Rules

- Allowed files: `.css`, `.woff2`, `.woff`, `.ttf`, `.otf`, `.txt`, `.md`, `.yaml`, `.yml`, `.json`, `.svg`, `.png`, `.jpg`, `.webp`. Nothing else, and no symbolic links.
- A stylesheet refers only to files inside the pack: no remote `@import`, `url()`, or `image-set()`, and no `data:` URLs.
- An SVG file has no `<script>`, no `<foreignObject>`, no event attributes, and no outside references.
- Every change to a published pack raises its `version`. Guides see an update only when the version is higher.

## Check it

From a checkout of cc-guide next to this repository:

```bash
uv run ../cc-guide/guide/toolkit/themepack.py check packs/<name> --build
```

It prints how each backend is supported (`native`, `mapped`, or `drafted` with the open options), or one line per problem, and builds a sample guide for every native and mapped backend. The pull request runs the same check. `--build` needs `uv`, Node.js 20, pandoc 3, `make`, and `git`.
