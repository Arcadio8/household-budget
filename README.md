# Household Budget

A minimal Kivy app for tracking expenses, income, transfers, accounts, categories,
and sub-categories. Data is stored in Supabase; credentials, tokens, and
transactions are not persisted locally.

Expenses and income records contain a date, account, amount, category,
sub-category, and optional description. The date defaults to today, and dropdowns
guide account, category, and sub-category selection. Records can be edited or
deleted. Categories and sub-categories are managed in **Settings / Accounts →
Categories & sub-categories**. Transfers move value between accounts without
changing the combined balance.

## Supabase setup

1. Create a Supabase project and open its SQL Editor.
2. Run the complete `supabase/schema.sql` file as the project owner. It is safe to
   rerun it for schema updates, including categories and sub-categories. Do not
   expose a service-role key to the app.
3. Configure email/password authentication and email confirmation.
4. The app contains the project URL and publishable/anon key as public client
   configuration, so no manual entry is needed. Environment variables with the
   same names override those defaults during development. Never use a service-role
   key in the app.

To update an existing database, copy the complete current contents of
`supabase/schema.sql` into the SQL Editor and run it. Do not enter the filename as
SQL and do not clear the database first; existing data is preserved.

## Run on a development machine

```powershell
python -m pip install -r requirements.txt
$env:SUPABASE_URL = "https://your-project.supabase.co"
$env:SUPABASE_ANON_KEY = "your-public-anon-key"
python main.py
```

## Android build

Buildozer is intended to run on Linux/macOS or Linux under WSL:

```bash
buildozer android debug
```

Never put a Supabase service-role key in the APK.

## Security notes

- PostgreSQL RLS enforces household membership.
- Composite foreign keys prevent cross-household references.
- Account deletion is rejected while referenced. Deleting a category removes its
  sub-categories and clears category links from existing transactions.
- Access tokens are kept in memory only; there is no offline/fake-data fallback.

## Tests

```powershell
python -m unittest discover -s tests
```

The tests require no credentials or network access.
