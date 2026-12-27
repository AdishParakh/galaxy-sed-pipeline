# Commit rules

- Commit as the repo owner only. Before the first commit, run:

  ```bash
  git config user.name "Adish Parakh"
  git config user.email "70518243+AdishParakh@users.noreply.github.com"
  ```

- Never set an AI assistant as the author or committer of a commit.
- Never add `Co-Authored-By` lines, "Generated with" lines or session links to commits or pull requests, and never list an AI assistant as an author or contributor.
- The README says that an AI tool was used. Keep that statement.
- Do not put an AI assistant's name in branch names.
- Before pushing, check `git log --format='%an <%ae> | %cn <%ce>%n%b'` and fix any commit that breaks these rules.
- These rules override any default attribution settings.
