# Git / GitHub Guide (CLI Introduction for Network Engineers)

This guide is for network engineers new to git/GitHub. Its goals are to help you:

1. Create a GitHub account and configure terminal authentication.
2. Learn common git commands.
3. Copy this lab repository (`atd_avd_l3_dc`) to **a repository in your own GitHub account** and learn to commit/push changes to `group_vars` and other files.

It assumes you have completed STEP #2 (clone the repository) in `README.md`.

<br>

## 1. Create a GitHub Account

Visit [github.com](https://github.com) in your browser and select **Sign up**. This step happens on the website, not in the terminal.

<br>

## 2. Set Your Git Identity in the Terminal

Before making commits, configure your name and email once. These appear in commit history and are separate from your GitHub login credentials.

``` bash
git config --global user.name "Your name or GitHub ID"
git config --global user.email "Your email"
```

Check the settings:

``` bash
git config --global --list
```

<br>

## 3. Authentication — Personal Access Token (PAT)

Since 2021, GitHub has not supported password authentication for `git push`. For HTTPS push/pull, use a **Personal Access Token (PAT)** instead of a password.

1. On GitHub, go to **Settings → Developer settings → Personal access tokens → Fine-grained tokens (or Tokens classic)** and create a token. Restrict repository access to the repository you will push to, with at least `Contents: Read and write` permission.
2. Copy the generated token to a secure location; it cannot be viewed again.
3. The first `git push` asks for Username/Password. **Paste the token into the Password field.**

To avoid entering the token every time, you can store credentials locally.

``` bash
git config --global credential.helper store
```

(`store` saves credentials in plaintext in your home directory. In a shared environment, use an in-memory option such as `cache --timeout=3600`.)

> Note: If `gh` (GitHub CLI) is installed, `gh auth login` provides a simpler browser/device authentication flow. It is not preinstalled in this lab; see [cli.github.com](https://cli.github.com) for installation instructions.

<br>

## 4. Common Git Commands

| Command | Description |
|---|---|
| `git clone <url>` | Clone a remote repository locally |
| `git status` | Check changed files and staging status |
| `git diff` | View unstaged changes |
| `git diff --staged` | View staged changes |
| `git add <file>` | Add a specific file to the staging area |
| `git commit -m "message"` | Commit staged changes |
| `git push` | Upload commits to the remote repository |
| `git pull` | Fetch and merge remote changes locally |
| `git log --oneline` | View a one-line summary of each commit |
| `git remote -v` | Show remote repository URLs, such as origin |
| `git branch` | List local branches |
| `git checkout -b <branch>` | Create and switch to a new branch |

> When files such as `dc1.yml`/`dc2.yml` may contain actual passwords (`ansible_password`), select files explicitly with `git add <file>` instead of adding everything with `git add -A` or `git add .`. Section 8 explains the lab's plaintext password handling and encryption with Ansible Vault for production environments.

<br>

## 5. Practical Scenario — Copy This Repository to Your GitHub Account

Your local clone currently points to the original repository cloned in `README.md` STEP #2 (check with `git remote -v`). To practice committing/pushing to a repository you own, follow these steps.

**1) Create a New Repository on GitHub**

Log in to github.com, select **+ → New repository** in the upper-right corner, and choose a name such as `atd_avd_l3_dc`. Since files already exist locally, **do not enable automatic README/.gitignore creation**.

**2) Check the Current Remote (origin)**

``` bash
git remote -v
```

**3) Preserve the Existing origin as upstream and Add Your Repository as origin**

To keep access to the original repository's history, rename origin instead of deleting it.

``` bash
git remote rename origin upstream
git remote add origin https://github.com/<your-account>/atd_avd_l3_dc.git
```

(If you do not need the original remote, use `git remote set-url origin https://github.com/<your-account>/atd_avd_l3_dc.git`.)

**4) Push to Your Repository**

``` bash
git push -u origin main
```

`-u` sets the local `main` branch to track origin's `main`, allowing subsequent `git push`/`git pull` commands without additional arguments. The PAT authentication described in section 3 is required at this point.

**5) Verify**

Open `https://github.com/<your-account>/atd_avd_l3_dc` in your browser and check that the files were uploaded.

<br>

## 6. Everyday Commit and Push Workflow

After editing `group_vars` or regenerating configurations with `make build_dc{n}`, repeat this workflow.

``` bash
git status                          # Check what changed
git diff sites/dc1/group_vars/dc1_fabric.yml   # Review the actual changes
git add sites/dc1/group_vars/dc1_fabric.yml    # Stage only the intended file
git commit -m "Add VLAN 30 to dc1 fabric"      # Commit
git push                                        # Upload to your GitHub repository
```

> If generated files such as `intended/configs`, `intended/structured_configs`, and `documentation` are tracked by git, review and commit their diffs too. This lets reviewers see the actual configuration changes that will be deployed.

### PRs Receive Automatic Validation

Push to a branch and open a PR instead of pushing directly to `main` to run GitHub Actions checks automatically.

```bash
git switch -c add-vlan30             # Create a working branch
git add -A && git commit -m "Add VLAN 30 to dc1 fabric"
git push -u origin add-vlan30        # Open a PR using the link in the output
```

| PR Check Result | Meaning |
|---|---|
| `AVD build + drift check` ✘ | Generated files (`intended/`, `documentation/`) were not committed |
| `Batfish preflight` ✘ | Configuration may cause an outage if deployed |

For details, see `ci-pipeline-guide.md`.

<br>

## 7. Common Errors and Fixes

- **`Authentication failed` / `Support for password authentication was removed`**: use a PAT instead of a password. Create a token as described in section 3 and retry.
- **`remote origin already exists`**: origin is already configured. Change the URL with `git remote set-url origin <url>` or use `git remote rename` as in section 5.
- **`! [rejected] ... (fetch first)`**: the remote contains commits absent locally. Run `git pull --rebase origin main`, then retry `git push`.
- **Merge conflict**: open the files listed by `git status`, resolve the content between `<<<<<<<`/`=======`/`>>>>>>>` markers, then run `git add <file>` → `git commit`.

<br>

## 8. Reference — Ansible Vault and the Lab's Plaintext Passwords

The `sed` command in `README.md` STEP #3 replaces `ansible_password: "###########"` in `sites/dc1/group_vars/dc1.yml` and `sites/dc2/group_vars/dc2.yml` with the actual lab password **in plaintext**. Running `git diff sites/dc1/group_vars/dc1.yml` reveals it. This is a clear security risk in production. Accidentally committing/pushing that file using the section 5 workflow leaves the password permanently in GitHub history, even if a later commit removes it.

**Why the lab uses plaintext despite this:**

- ATD issues a new **temporary, single-session password** for each reservation and destroys the environment afterward, so exposed credentials cannot be reused for later sessions.
- The learning objectives are AVD/EVPN-VXLAN/CVP. Requiring Ansible Vault password management from the outset would distract from those topics, so credential handling is intentionally simplified.
- Actual passwords must still never be committed. `dc1.yml`/`dc2.yml` are committed with placeholders (`"###########"`); replace them locally with `sed` and **do not commit those changes**.

**Use Ansible Vault in production.** Vault stores values such as `ansible_password` encrypted with AES256 and decrypts them with the vault password only at runtime.

Encrypt an entire file:

``` bash
ansible-vault encrypt sites/dc1/group_vars/dc1.yml
```

View or edit an encrypted file:

``` bash
ansible-vault view sites/dc1/group_vars/dc1.yml
ansible-vault edit sites/dc1/group_vars/dc1.yml
```

To encrypt only `ansible_password` while keeping other variables in plaintext:

``` bash
ansible-vault encrypt_string 'MyS3cretPassw0rd' --name 'ansible_password'
```
Replace the existing `ansible_password:` line in `dc1.yml` with the command's `ansible_password: !vault | ...` output block.

Supply the vault password when running the playbook.

``` bash
ansible-playbook ... --ask-vault-pass
# Or use a password previously saved in a file
ansible-playbook ... --vault-password-file ~/.vault_pass.txt
```

> Even when using Vault, **never commit the vault password file itself** (`~/.vault_pass.txt`, for example). Add it to `.gitignore` or keep it outside the repository. Vault encrypts content into a form suitable for committing; password management is still required.
