"""
Title: Automated GitHub Repository Publisher
Description: A Python utility to automatically publish code files and projects to GitHub using the Gemini AI API.
"""

import os
import re
import json
import base64
import time
import requests

# ==========================================
# CONFIGURATION & CONSTANTS
# ==========================================
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
CONFIG_PATH = os.path.join(BASE_DIR, "config.json")
DEFAULT_WORKSPACE = os.path.join(BASE_DIR, "Coding_Projects")
DEFAULT_PRACTICE_REPO = "Coding-Practice-Hub"

GEMINI_MODELS = [
    "gemini-4-hydrogen",
    "gemini-4-neon",
    "gemini-3.5-flash-lite",
    "gemini-2.5-flash",
]

SUPPORTED_EXTENSIONS = (
    ".py", ".c", ".cpp", ".h", ".java", ".js", ".ts",
    ".html", ".css", ".sql", ".sh", ".json", ".txt", ".md"
)

IGNORED_FILES = {
    "auto_github_publisher.py",
    "auto_github.py",
    "auto_github(public).py",
    "github_audit.py",
    "config.json",
}

IGNORED_DIRS = {".git", "__pycache__", "node_modules", "venv", ".venv", ".idea", ".vscode"}


# ==========================================
# UI & HELPER FUNCTIONS
# ==========================================
def print_header(title):
    print("\n" + "=" * 54)
    print(f"  {title}")
    print("=" * 54)


def github_headers(token):
    return {
        "Authorization": f"Bearer {token}",
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
    }


def ensure_workspace(folder_path):
    """Creates the coding workspace directory if it doesn't exist."""
    if not os.path.exists(folder_path):
        try:
            os.makedirs(folder_path, exist_ok=True)
            print(f"[INFO] Created workspace folder at: {folder_path}")
        except OSError as e:
            print(f"[WARNING] Could not create folder '{folder_path}': {e}")
            return BASE_DIR
    return folder_path


# ==========================================
# CONFIGURATION SETUP
# ==========================================
def setup_config():
    """Interactive first-time setup wizard for new users."""
    print_header("FIRST-TIME SETUP WIZARD")
    print("Welcome! Let's configure your credentials (saved locally in config.json).\n")

    github_token = input("1. Enter your GitHub Personal Access Token (ghp_... / github_pat_...): ").strip()
    if not github_token:
        raise ValueError("GitHub token cannot be empty.")

    print("\n[INFO] Verifying GitHub token...")
    res = requests.get(
        "https://api.github.com/user",
        headers=github_headers(github_token),
        timeout=20,
    )
    if res.status_code != 200:
        raise RuntimeError(f"Invalid GitHub token (HTTP {res.status_code}): {res.text}")

    username = res.json()["login"]
    print(f"[SUCCESS] Authenticated as GitHub user: {username}\n")

    gemini_key = input("2. Enter your Gemini API Key: ").strip()
    if not gemini_key:
        raise ValueError("Gemini API key cannot be empty.")

    print(f"\n3. Coding Workspace Folder (where you store your code/projects)")
    print(f"   Default: {DEFAULT_WORKSPACE}")
    custom_dir = input("   Press Enter to use default, or paste a custom folder path: ").strip()
    code_folder = custom_dir if custom_dir else DEFAULT_WORKSPACE
    code_folder = ensure_workspace(code_folder)

    print(f"\n4. Default Practice Repository Name (for daily/small programs)")
    custom_repo = input(f"   Press Enter for '{DEFAULT_PRACTICE_REPO}', or type your repo name: ").strip()
    practice_repo = custom_repo.replace(" ", "-") if custom_repo else DEFAULT_PRACTICE_REPO

    config = {
        "github_username": username,
        "github_token": github_token,
        "gemini_api_key": gemini_key,
        "code_folder": code_folder,
        "practice_repo": practice_repo,
    }

    with open(CONFIG_PATH, "w", encoding="utf-8") as f:
        json.dump(config, f, indent=4)

    print("\n[SUCCESS] Configuration saved to 'config.json'!")
    print("[TIP] Never share your 'config.json' file publicly—it contains your private keys.\n")
    return config


def load_or_setup_config():
    if os.path.exists(CONFIG_PATH):
        with open(CONFIG_PATH, "r", encoding="utf-8") as f:
            config = json.load(f)
        config["code_folder"] = ensure_workspace(config.get("code_folder", DEFAULT_WORKSPACE))
        return config
    return setup_config()


# ==========================================
# CODE INPUT & WORKSPACE SCANNER
# ==========================================
def get_pasted_code():
    print("\nPaste your code below. Type 'END' on a new line and press Enter when finished:")
    lines = []
    while True:
        try:
            line = input()
        except EOFError:
            break
        if line.strip() == "END":
            break
        lines.append(line)

    code = "\n".join(lines).strip()
    if not code:
        raise ValueError("No code was pasted.")

    print("\nSelect language extension:")
    print("  1. Python (.py) [Default]")
    print("  2. C (.c)")
    print("  3. C++ (.cpp)")
    print("  4. Java (.java)")
    print("  5. JavaScript (.js)")
    print("  6. Other (type manually)")
    ext_map = {"1": ".py", "2": ".c", "3": ".cpp", "4": ".java", "5": ".js"}
    choice = input("Choice (1-6, Enter for .py): ").strip() or "1"

    if choice == "6":
        ext = input("Enter extension (e.g., .html): ").strip()
        if not ext.startswith("."):
            ext = "." + ext
    else:
        ext = ext_map.get(choice, ".py")

    return {"mode": "single", "files": [{"rel_path": f"script{ext}", "content": code}], "ext": ext}


def scan_workspace(target_folder):
    """Scans workspace for individual code files and project subfolders."""
    single_files = []
    project_folders = []

    try:
        entries = sorted(os.listdir(target_folder))
    except PermissionError:
        print(f"[ERROR] Permission denied while accessing '{target_folder}'.")
        return [], []

    for entry in entries:
        full_path = os.path.join(target_folder, entry)
        if os.path.isdir(full_path):
            if not entry.startswith(".") and entry not in IGNORED_DIRS:
                # Check if folder contains at least one supported file
                has_code = False
                for root, dirs, files in os.walk(full_path):
                    dirs[:] = [d for d in dirs if not d.startswith(".") and d not in IGNORED_DIRS]
                    if any(f.lower().endswith(SUPPORTED_EXTENSIONS) and f.lower() not in IGNORED_FILES for f in files):
                        has_code = True
                        break
                if has_code:
                    project_folders.append((entry, full_path))
        elif os.path.isfile(full_path):
            if entry.lower().endswith(SUPPORTED_EXTENSIONS) and entry.lower() not in IGNORED_FILES:
                single_files.append((entry, full_path))

    # Also find nested single files for convenience
    nested_files = []
    for root, dirs, files in os.walk(target_folder):
        dirs[:] = sorted(d for d in dirs if not d.startswith(".") and d not in IGNORED_DIRS)
        if os.path.abspath(root) == os.path.abspath(target_folder):
            continue
        for f in sorted(files):
            if f.lower().endswith(SUPPORTED_EXTENSIONS) and f.lower() not in IGNORED_FILES:
                full_p = os.path.join(root, f)
                rel_p = os.path.relpath(full_p, target_folder).replace("\\", "/")
                nested_files.append((rel_p, full_p))

    return single_files + nested_files, project_folders


def read_project_folder(folder_path):
    """Reads all supported code files inside a project folder."""
    collected = []
    for root, dirs, files in os.walk(folder_path):
        dirs[:] = sorted(d for d in dirs if not d.startswith(".") and d not in IGNORED_DIRS)
        for f in sorted(files):
            if f.lower().endswith(SUPPORTED_EXTENSIONS) and f.lower() not in IGNORED_FILES:
                full_path = os.path.join(root, f)
                rel_path = os.path.relpath(full_path, folder_path).replace("\\", "/")
                try:
                    with open(full_path, "r", encoding="utf-8", errors="ignore") as file_obj:
                        collected.append({"rel_path": rel_path, "content": file_obj.read()})
                except OSError:
                    continue
    if not collected:
        raise ValueError("No readable code files found in the selected folder.")
    return collected


def get_code_input(workspace_folder):
    print("\nHow would you like to provide your code?")
    print(f"  1. Select a single file from Workspace ({workspace_folder})")
    print(f"  2. Select a multi-file Project Folder from Workspace")
    print("  3. Paste code directly in terminal")
    choice = input("Choose an option (1, 2, or 3) [Default: 1]: ").strip() or "1"

    if choice == "3":
        return get_pasted_code()

    files_list, folders_list = scan_workspace(workspace_folder)

    if choice == "2":
        if not folders_list:
            print(f"\n[INFO] No project subfolders found in '{workspace_folder}'.")
            custom = input("Enter a custom project folder path (or press Enter to paste code instead): ").strip()
            if custom and os.path.isdir(custom):
                files = read_project_folder(custom)
                return {"mode": "project", "folder_name": os.path.basename(custom), "files": files, "ext": ".py"}
            return get_pasted_code()

        print(f"\nProject Folders in '{workspace_folder}':")
        print("-" * 54)
        for idx, (name, _) in enumerate(folders_list, start=1):
            print(f"  {idx}. [DIR] {name}/")
        print("-" * 54)

        while True:
            sel = input("Enter folder number: ").strip()
            if sel.isdigit() and 1 <= int(sel) <= len(folders_list):
                folder_name, full_path = folders_list[int(sel) - 1]
                files = read_project_folder(full_path)
                print(f"[INFO] Loaded {len(files)} file(s) from '{folder_name}/'.")
                return {"mode": "project", "folder_name": folder_name, "files": files, "ext": ""}
            print("[ERROR] Invalid selection. Please enter a valid number.")

    # Default: Choice 1 (Single file)
    if not files_list:
        print(f"\n[INFO] No supported code files found in '{workspace_folder}'.")
        print("       Put your code files inside that folder to select them easily.")
        custom = input("Enter full file path (or press Enter to paste code instead): ").strip()
        if custom and os.path.isfile(custom):
            with open(custom, "r", encoding="utf-8", errors="ignore") as f:
                ext = os.path.splitext(custom)[1] or ".py"
                return {"mode": "single", "files": [{"rel_path": os.path.basename(custom), "content": f.read()}], "ext": ext}
        return get_pasted_code()

    print(f"\nFiles in '{workspace_folder}':")
    print("-" * 54)
    for idx, (rel_path, _) in enumerate(files_list, start=1):
        print(f"  {idx}. {rel_path}")
    print("-" * 54)

    while True:
        sel = input("Enter file number: ").strip()
        if sel.isdigit() and 1 <= int(sel) <= len(files_list):
            rel_path, full_path = files_list[int(sel) - 1]
            with open(full_path, "r", encoding="utf-8", errors="ignore") as f:
                ext = os.path.splitext(full_path)[1] or ".py"
                return {"mode": "single", "files": [{"rel_path": os.path.basename(full_path), "content": f.read()}], "ext": ext}
        print("[ERROR] Invalid selection. Please enter a valid number.")


# ==========================================
# GEMINI AI ANALYSIS (MULTI-MODEL FALLBACK)
# ==========================================
def build_code_summary_for_ai(code_payload):
    """Builds a clean text snapshot of single or multi-file code for Gemini."""
    if code_payload["mode"] == "single":
        return code_payload["files"][0]["content"][:12000]

    parts = []
    total_chars = 0
    for item in code_payload["files"]:
        snippet = f"--- FILE: {item['rel_path']} ---\n{item['content'][:3000]}\n"
        if total_chars + len(snippet) > 14000:
            break
        parts.append(snippet)
        total_chars += len(snippet)
    return "\n".join(parts)


def analyze_with_gemini(api_key, code_payload, is_new_project=False):
    code_snapshot = build_code_summary_for_ai(code_payload)
    ext = code_payload.get("ext", "")
    is_multi = code_payload["mode"] == "project"

    if is_new_project:
        prompt = f"""
Analyze the following source code and return ONLY a valid JSON object (no markdown fences, no extra text) with these exact keys:
- "repo_name": A clean, professional GitHub repository name in Title-Kebab-Case (e.g., "Student-Grade-Calculator", "CLI-Weather-Assistant", no spaces).
- "filename": A clean lowercase snake_case filename ending with '{ext}' (e.g., "grade_calculator.py"). Ignore if multi-file.
- "title": A clean, professional project title (3 to 6 words, Title Case).
- "description": A clear, professional 1-2 line repository description.
- "commit_msg": A conventional commit message (e.g., "feat: initial commit for student grade calculator").
- "readme_md": A clean, well-structured, professional README.md in Markdown (with project title, overview, key features, tech stack, and how to run).

Project Type: {"Multi-file project" if is_multi else f"Single file ({ext})"}
Code:
{code_snapshot}
"""
    else:
        prompt = f"""
Analyze the following source code and return ONLY a valid JSON object (no markdown fences, no extra text) with these exact keys:
- "filename": A clean lowercase snake_case filename ending with '{ext}' (e.g., "largest_number_finder.py").
- "folder": One clean Title_Case category folder name (choose from: Basics, Conditionals, Loops, Functions, Data_Structures, OOP, Mini_Projects, Algorithms, Web, C_Programs).
- "title": A clean, professional short title (3 to 6 words, Title Case).
- "description": A clear 1-2 line description of what the code does.
- "commit_msg": A conventional commit message (e.g., "feat: add largest number finder").

Code:
{code_snapshot}
"""

    payload = {"contents": [{"parts": [{"text": prompt}]}]}
    last_error = "Unknown error"

    print("\n[AI] Analyzing code with Gemini...")

    for model in GEMINI_MODELS:
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={api_key}"
        for attempt in range(1, 3):
            try:
                res = requests.post(url, json=payload, timeout=35)
                if res.status_code == 200:
                    raw_text = res.json()["candidates"][0]["content"]["parts"][0]["text"].strip()
                    raw_text = re.sub(r"^```(?:json)?\s*|\s*```$", "", raw_text, flags=re.MULTILINE).strip()
                    return json.loads(raw_text)

                last_error = f"{model} (HTTP {res.status_code}): {res.text[:150]}"
                if res.status_code in (429, 500, 503):
                    print(f"[WARN] Model '{model}' is busy (attempt {attempt}/2). Retrying in 2s...")
                    time.sleep(2)
                else:
                    print(f"[INFO] Switching from '{model}' (HTTP {res.status_code}) to next model...")
                    break
            except (requests.RequestException, json.JSONDecodeError, KeyError) as e:
                last_error = f"{model} Error: {e}"
                print(f"[WARN] Issue with '{model}' (attempt {attempt}/2). Retrying...")
                time.sleep(2)

    raise RuntimeError(f"All Gemini models failed. Last error: {last_error}")


def add_header_comment(code, ext, title, description):
    if ext == ".py":
        return f'"""\nTitle: {title}\nDescription: {description}\n"""\n\n' + code
    if ext in (".c", ".cpp", ".java", ".js", ".ts", ".css"):
        return f"/*\n * Title: {title}\n * Description: {description}\n */\n\n" + code
    return code


# ==========================================
# GITHUB API OPERATIONS
# ==========================================
def list_user_repos(token):
    url = "https://api.github.com/user/repos?sort=updated&per_page=30"
    res = requests.get(url, headers=github_headers(token), timeout=20)
    if res.status_code != 200:
        raise RuntimeError(f"Failed to fetch repositories (HTTP {res.status_code}): {res.text}")
    return [r["name"] for r in res.json()]


def repo_exists(username, token, repo_name):
    url = f"https://api.github.com/repos/{username}/{repo_name}"
    res = requests.get(url, headers=github_headers(token), timeout=15)
    return res.status_code == 200


def create_new_repo(token, repo_name, description, is_private=False):
    payload = {
        "name": repo_name,
        "description": description,
        "private": is_private,
        "auto_init": False,
    }
    res = requests.post(
        "https://api.github.com/user/repos",
        headers=github_headers(token),
        json=payload,
        timeout=25,
    )
    if res.status_code != 201:
        raise RuntimeError(f"Failed to create repository (HTTP {res.status_code}): {res.text}")
    return res.json()["name"]


def push_file_to_github(username, token, repo, file_path, content, commit_msg):
    file_path = file_path.lstrip("/").replace("\\", "/")
    url = f"https://api.github.com/repos/{username}/{repo}/contents/{file_path}"
    headers = github_headers(token)

    sha = None
    get_res = requests.get(url, headers=headers, timeout=20)
    if get_res.status_code == 200:
        sha = get_res.json().get("sha")

    encoded = base64.b64encode(content.encode("utf-8")).decode("utf-8")
    payload = {
        "message": commit_msg,
        "content": encoded,
    }
    if sha:
        payload["sha"] = sha

    put_res = requests.put(url, headers=headers, json=payload, timeout=30)
    if put_res.status_code in (200, 201):
        return put_res.json()["content"]["html_url"]
    raise RuntimeError(f"GitHub upload failed for '{file_path}' (HTTP {put_res.status_code}): {put_res.text}")


# ==========================================
# MAIN APPLICATION WORKFLOW
# ==========================================
def main():
    print_header("AI GITHUB AUTO-PUBLISHER")

    try:
        config = load_or_setup_config()
    except Exception as e:
        print(f"\n[ERROR] Setup failed: {e}")
        return

    username = config["github_username"]
    token = config["github_token"]
    gemini_key = config["gemini_api_key"]
    practice_repo = config.get("practice_repo", DEFAULT_PRACTICE_REPO)
    code_folder = config.get("code_folder", DEFAULT_WORKSPACE)

    print(f"Logged in as : {username}")
    print(f"Workspace    : {code_folder}")
    print("\nWhat would you like to do?")
    print(f"  1. Publish practice code to '{practice_repo}'")
    print("  2. Publish to an existing GitHub repository")
    print("  3. Create a NEW Project Repository (+ Auto README.md)")
    print("  4. Reconfigure Settings (API Keys / Workspace Folder)")

    mode = input("\nSelect an option (1-4): ").strip()
    if mode == "4":
        try:
            setup_config()
        except Exception as e:
            print(f"[ERROR] Reconfiguration failed: {e}")
        return

    if mode not in ("1", "2", "3"):
        print("[ERROR] Invalid option selected.")
        return

    is_new_project = (mode == "3")
    selected_repo = practice_repo

    if mode == "2":
        try:
            repos = list_user_repos(token)
            if not repos:
                print("[INFO] No existing repositories found on your account.")
                return
            print("\nYour GitHub Repositories:")
            print("-" * 54)
            for idx, r in enumerate(repos, start=1):
                print(f"  {idx}. {r}")
            print("-" * 54)
            r_sel = input("Enter repository number: ").strip()
            if not (r_sel.isdigit() and 1 <= int(r_sel) <= len(repos)):
                print("[ERROR] Invalid repository number.")
                return
            selected_repo = repos[int(r_sel) - 1]
        except Exception as e:
            print(f"[ERROR] {e}")
            return

    try:
        code_payload = get_code_input(code_folder)
        ai = analyze_with_gemini(gemini_key, code_payload, is_new_project=is_new_project)
    except Exception as e:
        print(f"\n[ERROR] {e}")
        return

    is_multi = (code_payload["mode"] == "project")
    ext = code_payload.get("ext", "")
    filename = ai.get("filename", f"script{ext}")
    if not is_multi and ext and not filename.endswith(ext):
        filename += ext

    folder = ai.get("folder", "General")
    title = ai.get("title", "Code Project")
    description = ai.get("description", "Published via AI GitHub Auto-Publisher")
    commit_msg = ai.get("commit_msg", f"feat: add {title.lower()}")

    print("\n" + "-" * 54)
    print("  AI SUGGESTED METADATA (Press Enter to accept defaults)")
    print("-" * 54)
    if is_new_project:
        repo_name = ai.get("repo_name", "New-Code-Project").replace(" ", "-")
        print(f"  New Repo Name  : {repo_name}")
    else:
        repo_name = selected_repo
        print(f"  Target Repo    : {selected_repo}")
        print(f"  Target Folder  : {folder}")

    if is_multi:
        print(f"  Files to Push  : {len(code_payload['files'])} file(s) from '{code_payload['folder_name']}/'")
    else:
        print(f"  Filename       : {filename}")

    print(f"  Title          : {title}")
    print(f"  Description    : {description}")
    print(f"  Commit Message : {commit_msg}")
    print("-" * 54)

    is_private = False
    if is_new_project:
        custom_repo = input(f"\nChange Repo Name? (Enter to keep '{repo_name}'): ").strip()
        if custom_repo:
            repo_name = custom_repo.replace(" ", "-")
        vis = input("Repository visibility? (public/private) [Default: public]: ").strip().lower()
        is_private = (vis == "private")
        folder = ""
    else:
        custom_folder = input(f"\nChange Target Folder? (Enter to keep '{folder}', type '.' for root): ").strip()
        if custom_folder == ".":
            folder = ""
        elif custom_folder:
            folder = custom_folder

    if not is_multi:
        custom_file = input(f"Change Filename? (Enter to keep '{filename}'): ").strip()
        if custom_file:
            filename = custom_file if (not ext or custom_file.endswith(ext)) else custom_file + ext

        add_doc = input("Add Title & Description comment header to code? (Y/n) [Default: Y]: ").strip().lower()
        if add_doc != "n":
            code_payload["files"][0]["content"] = add_header_comment(
                code_payload["files"][0]["content"], ext, title, description
            )

    target_display = repo_name
    confirm = input(f"\nReady to publish to '{username}/{target_display}'? (Y/n) [Default: Y]: ").strip().lower()
    if confirm == "n":
        print("[INFO] Publish cancelled by user.")
        return

    try:
        if is_new_project:
            print(f"\n[GITHUB] Creating new repository '{repo_name}'...")
            selected_repo = create_new_repo(token, repo_name, description, is_private=is_private)
        elif mode == "1" and not repo_exists(username, token, selected_repo):
            print(f"\n[GITHUB] Practice repo '{selected_repo}' not found. Creating it automatically...")
            selected_repo = create_new_repo(token, selected_repo, "My coding practice repository", is_private=False)

        print(f"[GITHUB] Uploading {len(code_payload['files'])} file(s)...")
        last_url = ""
        for item in code_payload["files"]:
            target_name = item["rel_path"] if is_multi else filename
            repo_file_path = f"{folder}/{target_name}" if folder else target_name
            last_url = push_file_to_github(
                username, token, selected_repo, repo_file_path, item["content"], commit_msg
            )
            print(f"  [OK] Uploaded: {repo_file_path}")

        if is_new_project and ai.get("readme_md"):
            print("[GITHUB] Uploading AI-generated README.md...")
            readme_url = push_file_to_github(
                username, token, selected_repo, "README.md", ai["readme_md"], "docs: add README.md"
            )
            print(f"  [OK] README Link: {readme_url}")

        print("\n" + "=" * 54)
        print(f"  SUCCESS! Repository: https://github.com/{username}/{selected_repo}")
        if not is_multi:
            print(f"  File Link: {last_url}")
        print("=" * 54)

    except Exception as e:
        print(f"\n[ERROR] Publishing failed: {e}")


if __name__ == "__main__":
    main()