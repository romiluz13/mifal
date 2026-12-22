# The task record stays one Markdown file, and `mifal flow` writes it

In 0.6.0 the lead wrote the record and the briefs by hand, and the validator refused them mostly over form. `mifal flow` now writes the lines, boxes and stamps, and the agent supplies only what needs judgement: what done means, evidence, reasons and the human's quotes. The record stays the Markdown file the gates, the adapter, Git and people already read.

Rejected: a JSON store as the source with Markdown generated from it. It would add a second state file to keep in step, and take away a record that any agent or person can read and repair without Mifal.

Consequence: the validator still parses Markdown, and a hand edit stays legal, so the gates check the whole record every time.
