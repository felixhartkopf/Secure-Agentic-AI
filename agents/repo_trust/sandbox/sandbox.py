"""
The sandbox is created for every new repository that is scanned. Once the sandbox is created, the repository is cloned into the sandbox and the agent can start analyzing the code by using the tools defined in tools.py.
"""

import asyncio

from microsandbox import Destination, Network, NetworkPolicy, Rule, Sandbox

REPO_URL = "https://github.com/felixhartkopf/Secure-Agentic-AI.git"
REPO_DIR = "/repo"  # where the repository is cloned inside the sandbox

# Everything is blocked except DNS and github.com: the clone works, but code from the
# repository cannot send data anywhere else. strict=False matches github.com by its TLS
# server name without TLS interception (strict mode would need intercept_tls=True).
GITHUB_ONLY = Network(
    policy=NetworkPolicy(rules=(*Rule.allow_dns(), Rule.allow(destination=Destination.domain("github.com")))),
    strict=False,
)


async def main():
    # "async with" stops the sandbox at the end, also after an error; ephemeral=True then deletes it.
    async with await Sandbox.create(
        "repo-scan",
        image="python",      # Debian-based image that already contains git
        cpus=1,
        memory=512,          # MiB
        network=GITHUB_ONLY,
        ephemeral=True,      # nothing of the sandbox is kept once it stops
        replace=True,        # a leftover sandbox with the same name is replaced
    ) as sandbox:
        clone = await sandbox.exec("git", ["clone", REPO_URL, REPO_DIR], timeout=300)
        if not clone.success:  # git writes its progress and errors to stderr
            raise RuntimeError(f"git clone failed (exit code {clone.exit_code}):\n{clone.stderr_text}")

        readme = await sandbox.exec("cat", [f"{REPO_DIR}/README.md"])
        print(readme.stdout_text)  # the output comes back from the microVM to this machine


asyncio.run(main())
