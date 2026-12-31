# Changes

## 1.0.4 (2026-12-31)

- Settings shows which version you have, under About Jobrat.

## 1.0.3 (2026-12-31)

- The name is now written Jobrat, not JobRat.

## 1.0.2 (2026-12-22)

This version fixes security problems. Please update.

- A web page made for the purpose could freeze Jobrat while it looked for a company's logo.
- On a server with several accounts, one person could use the Reactive Resume connection to read pages on the server's own network.
- With Google sign-in on, a prepared link could add its own headers to Jobrat's reply.
- Idle connections could use up the server, and connecting new apps could be blocked for a day.
- A stranger's wrong passwords no longer lock you out from your own address. Behind a reverse proxy, set `CLIENT_IP_HEADER` for this; the README says how.
- An API key can no longer make other keys. Check the list of keys in Settings and revoke any you don't recognise.
- Cells in the CSV download that start like a formula are now plain text.
- Restoring a download checks its values, and large files are read one at a time.
- Jobrat stops running as root in more cases where it can't change the owner of the data folder. A new data folder is private to the user Jobrat runs as.
- Pages only run scripts that come from Jobrat itself.

## 1.0.1 (2026-12-22)

- When you haven't applied for anything yet, Home says how many jobs are in Review and opens them.

## 1.0.0 (2026-12-22)

The first public version.

- Track applications in a list or on a board, with the job ad saved in full.
- Interviews with time, link, notes, outcome and the questions you were asked.
- A company field that suggests names as you type, with a built-in list of thousands.
- Company profiles, CVs, cover letter snippets and prepared answers.
- Stats: which route, source and CV get replies.
- [Chrome extension](https://github.com/stefan-bc/jobrat-chrome) that saves the job ad you are looking at.
- Claude and other AI apps can read and update your jobs over MCP.
- Import from a spreadsheet, download everything, and put a download back.
- Daily backups, with optional encrypted copies in online storage.
- Several people on one server, each with their own account. Passwords and two-step sign-in are built in.
- A ready-made Docker image for PCs and ARM machines.
