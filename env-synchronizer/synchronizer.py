import subprocess
import os
import re
import logging
import urllib.request

# Example of log: [2026-07-31T06-21-44]: Helmfile configuration applied successfully
logging.basicConfig(
    level=logging.INFO,
    format="[%(asctime)s]: %(message)s",
    datefmt="%Y-%m-%dT%H-%M-%S",
)

# Example of GIT_VALUES: git::https://github.com/TourmalineCore/home.git@/ui/ci/values.yaml?ref=0427b7188162e4b199b7ecae55b1e27e11d48097
GIT_VALUES = re.compile(r"git::https://github\.com/([^/]+)/([^/]+?)\.git@(/[^?]+)\?ref=(\S+)")
RELEASE_NAME = re.compile(r"^\s*- name:\s*(\S+)")

def run(cmd):
    # Popen is used to read command output line by line. We used `subprocess.run`, which doesn't allow to print logs line by line
    process = subprocess.Popen(
        cmd,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True
    )

    for line in process.stdout:
        # rstrip() removes spaces and line break characters. Without this step there might be a situation when end of line contains `\n` or `\r` symbols
        logging.info(line.rstrip())

    # Handling error termination. Without this step command will be recognized as successfull even if it finished with an error. 
    if process.wait() != 0:
        raise subprocess.CalledProcessError(process.wait(), cmd)

def download_git_values(helmfile_path):
    # Values files are saved next to the helmfile, because paths inside helmfile are relative to it
    helmfile_dir = os.path.dirname(helmfile_path)

    with open(helmfile_path) as file:
        lines = file.readlines()

    release = None

    for i, line in enumerate(lines):
        name_match = RELEASE_NAME.match(line)
        if name_match:
            release = name_match.group(1)

        git_match = GIT_VALUES.search(line)
        if git_match:
            owner, repo, path, ref = git_match.groups()
            url = f"https://raw.githubusercontent.com/{owner}/{repo}/{ref}{path}"
            filename = f"{release}-values.yaml"

            logging.info(f"Downloading {url} -> {filename}")
            urllib.request.urlretrieve(url, os.path.join(helmfile_dir, filename))
            lines[i] = GIT_VALUES.sub(filename, line)

    with open(helmfile_path, "w") as file:
        file.writelines(lines)

if (os.getenv("SYNCHRONIZER_ENABLED") == "true"):

    logging.info(f'Cloning repository {os.getenv("ENV_REPOSITORY")}')
    run(["git", "clone", f'https://github.com/{os.getenv("ENV_REPOSITORY")}.git', "--progress"])
    logging.info(f'Repository {os.getenv("ENV_REPOSITORY")} cloned successfully')

    logging.info('Downloading git values')
    download_git_values(os.getenv("PATH_TO_HELMFILE"))
    logging.info('Git values downloaded and helmfile updated')

    logging.info('Cleaning up helmfile cache')
    run(['helmfile', 'cache', 'cleanup'])
    logging.info('Helmfile cache cleaned')

    logging.info('Applying new configuration')
    # The --concurrency 1 flag was used to process only one service at a time, thereby consuming fewer resources.
    run(['helmfile', '--environment', f'{os.getenv("NAMESPACE")}', '--namespace', f'{os.getenv("NAMESPACE")}', '-f', f'{os.getenv("PATH_TO_HELMFILE")}', 'apply', '--concurrency', '1'])
    logging.info('Helmfile configuration applied successfully')

else:
    logging.info('SYNCHRONIZER IS DISABLED')
