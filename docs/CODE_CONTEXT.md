# Code context for engineering assistants

## Use two complementary views

The curated OKF corpus explains intent, authority and design history. A code index describes the implementation at a particular revision. Keep both source-linked and independently rebuildable; code-derived relationships do not become accepted architectural decisions.

## Initial selection

Use ripgrep/file discovery and the harness/editor's available language navigation for the scaffold. Re-read actual definitions and callers before editing. Do not add a graph service just to index the current small codebase.

| Capability | Candidate | Use and limit |
| --- | --- | --- |
| Exact text/file lookup | ripgrep | Cheap baseline; names alone do not resolve semantic references |
| Definitions/references | Language server or Tree-sitter tags | Useful navigation; parser tags are not full type-aware resolution |
| Structural patterns | ast-grep | Syntax-aware search and refactoring; not a persistent architectural knowledge base |
| Code/dependency graph | Graphify | Candidate after baseline import; evaluate revision fidelity, extraction scope and Kiro access |
| Curated project meaning | Existing OKF corpus | Reviewed intent/context; does not substitute for reading current code |

## Graphify assessment

The upstream project describes local Tree-sitter code extraction plus semantic processing for documents, with extracted versus inferred relationships and CLI/MCP access. Those are upstream descriptions, not a measured benefit or a verified integration here. Its README names several assistants; this does not establish Kiro compatibility. A document semantic pass may use a model even when code parsing is local.

After baseline import, benchmark a pinned version on representative questions: find an entry point, trace a tool call, locate state writers and assess the impact of an interface change. Compare answer correctness and source coverage against direct search, not only latency or token counts. Verify incremental invalidation after edits, ignored/private files, model/network behaviour and licence requirements. Demonstrate Kiro MCP or CLI access before adopting it. Keep any generated index outside canonical OKF truth and record the exact code revision; do not overwrite curated claims with inferred edges.

Decision: **evaluate Graphify; do not install it as a mandatory dependency yet**. The project currently has more design material than runtime code, so adoption before the baseline is imported would not test its main benefit.

## References

- [Graphify source and README](https://github.com/Graphify-Labs/graphify)
- [Tree-sitter code navigation](https://github.com/tree-sitter/tree-sitter/blob/master/docs/src/4-code-navigation.md)
- [ast-grep](https://github.com/ast-grep/ast-grep)
- [OKF decision](adr/0008-curated-okf.md)
