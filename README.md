### Quantumberg AI

Central AI Platform for Quantumberg

### Installation

You can install this app using the [bench](https://github.com/frappe/bench) CLI:

```bash
cd $PATH_TO_YOUR_BENCH
bench get-app $URL_OF_THIS_REPO --branch version-16
bench install-app quantumberg_ai
```

### Native Education evaluation

The Education workspace uses native `Course`, `Assessment Plan`, and `Assessment Result` documents. Its Custom Fields are shipped in the app fixtures and are synchronized by the normal Frappe migration. Existing AI Education DocTypes and records are retained; the native workflow does not create or delete them.

Enable an AI provider in **AI Provider Settings** and select it as the default. Syllabus embeddings are stored in PostgreSQL with pgvector. Configure the database DSN outside source control, using either the `ai_education_pgvector_dsn` site setting or the `AI_EDUCATION_PGVECTOR_DSN` environment variable. The configured database must have the pgvector extension installed and allow the app to create `public.quantumberg_course_syllabus_vectors`; non-default embedding dimensions use a dimension-suffixed table.

The default Google AI Studio embedding model is `gemini-embedding-001` with 768 dimensions. The optional site settings `ai_education_embedding_model` and `ai_education_embedding_dimensions` can override these defaults; reprocess each syllabus after changing the default provider, embedding model, or dimensions. OpenAI-compatible providers also require `ai_education_embedding_model` to be set.

AI provider requests use a configurable output-token limit of 4096 by default. Override it in site configuration with `ai_education_max_completion_tokens` (for example, `512` to reduce usage). OpenRouter requests use the model-supported `max_tokens` parameter; other compatible chat APIs use `max_completion_tokens`.

Upload and process the Course syllabus and Assessment Plan question paper before generating evaluations. The dashboard can queue one student's result or all results in the Assessment Plan's Student Group. Evaluations remain in **Pending Review** until a teacher reviews the question-level evidence, adjusts marks or feedback if needed, and approves them. Approval does not submit or publish the native Assessment Result.

Assessment Plans include an optional **AI Evaluation Instructions** field for marking guidance shared across that assessment (for example, acceptable equivalent answers or partial-credit rules). Enter concise instructions before generating evaluations; printed question marks remain authoritative.

For exam operations, the app also ships **Exam Controller**, **Head Examiner**, and **Evaluator** roles. Bulk scripts can be uploaded through **Exam Batch Upload**; QR pages containing `ROLL:<student-id>` are matched to native Assessment Results and private answer-sheet files. Approximately 15% of generated evaluations are randomly routed for mandatory moderation, and the review workspace masks student identity for Evaluator-only sessions.

### Contributing

This app uses `pre-commit` for code formatting and linting. Please [install pre-commit](https://pre-commit.com/#installation) and enable it for this repository:

```bash
cd apps/quantumberg_ai
pre-commit install
```

Pre-commit is configured to use the following tools for checking and formatting your code:

- ruff
- eslint
- prettier
- pyupgrade
### CI

This app can use GitHub Actions for CI. The following workflows are configured:

- CI: Installs this app and runs unit tests on every push to `develop` branch.
- Linters: Runs [Frappe Semgrep Rules](https://github.com/frappe/semgrep-rules) and [pip-audit](https://pypi.org/project/pip-audit/) on every pull request.


### License

mit
