# H9 and the S2 schema review

The diff from 495700f adds 27 optional material fields and eight optional
material-preview fields behind a new preview mode. The comparison covered
src/bridge/schemas.ts and its h8-fields dependency. The add_modifier and
edit_mesh schemas, their projection inputs, their field inventory and the
resolved Zod version retain their earlier definitions and checks. The review
pins now cover the new source bytes. The independent S2 mutation oracle and
negative controls retain their frozen expectation files.
