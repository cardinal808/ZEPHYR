### Panel: every number and date formatter comes from one cache

Chrome 159 could get stuck in a garbage collection on the Plan tab and stop responding to clicks. Many panel views created a new number or date formatter for every value on every redraw. Such formatters are heavy objects outside the normal JavaScript memory. All of them now come from the shared cache in `format.ts`, and a test keeps it that way.
