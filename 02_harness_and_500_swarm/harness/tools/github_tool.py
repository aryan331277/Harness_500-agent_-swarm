from __future__ import annotations
import base64
import os
import httpx
import time
from typing import Any, Dict, Optional


class GitHubAgentTool:
    """Tool for autonomous agents to interact with GitHub via REST API."""

    def __init__(self, token: Optional[str] = None, username: Optional[str] = None):
        self.token = token or os.environ.get("GITHUB_TOKEN", "")
        self.username = username or os.environ.get("GITHUB_USER", "aryan331277")
        self.base_url = "https://api.github.com"

    def _headers(self) -> Dict[str, str]:
        return {
            "Authorization": f"Bearer {self.token}",
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
        }

    def _request(self, method: str, endpoint: str, payload: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        url = f"{self.base_url}{endpoint}"
        try:
            with httpx.Client(timeout=30.0) as client:
                res = client.request(method, url, headers=self._headers(), json=payload)
                if res.status_code in (200, 201):
                    return res.json()
                elif res.status_code == 204:
                    return {"status": "success", "status_code": 204}
                else:
                    try:
                        err_json = res.json()
                    except Exception:
                        err_json = {"text": res.text}
                    return {"error": True, "status_code": res.status_code, "message": err_json}
        except Exception as e:
            return {"error": True, "message": str(e)}

    def get_user(self) -> Dict[str, Any]:
        return self._request("GET", "/user")

    def create_repository(self, name: str, description: str = "", private: bool = False) -> Dict[str, Any]:
        payload = {
            "name": name,
            "description": description,
            "private": private,
            "auto_init": True,
        }
        return self._request("POST", "/user/repos", payload=payload)

    def get_repo(self, repo_name: str) -> Dict[str, Any]:
        repo_slug = repo_name if "/" in repo_name else f"{self.username}/{repo_name}"
        return self._request("GET", f"/repos/{repo_slug}")

    def create_or_update_file(
        self,
        repo_name: str,
        file_path: str,
        content: str,
        commit_message: str,
        branch: str = "main",
    ) -> Dict[str, Any]:
        repo_slug = repo_name if "/" in repo_name else f"{self.username}/{repo_name}"
        
        # Check if file exists to get sha
        existing = self._request("GET", f"/repos/{repo_slug}/contents/{file_path}?ref={branch}")
        sha = None
        if not existing.get("error") and "sha" in existing:
            sha = existing["sha"]

        b64_content = base64.b64encode(content.encode("utf-8")).decode("utf-8")
        payload: Dict[str, Any] = {
            "message": commit_message,
            "content": b64_content,
            "branch": branch,
        }
        if sha:
            payload["sha"] = sha

        return self._request("PUT", f"/repos/{repo_slug}/contents/{file_path}", payload=payload)

    def create_branch(self, repo_name: str, new_branch: str, from_branch: str = "main") -> Dict[str, Any]:
        repo_slug = repo_name if "/" in repo_name else f"{self.username}/{repo_name}"
        ref_res = {}
        for _ in range(5):
            ref_res = self._request("GET", f"/repos/{repo_slug}/git/ref/heads/{from_branch}")
            if not ref_res.get("error"):
                break
            time.sleep(1.0)
        if ref_res.get("error"):
            return ref_res
        sha = ref_res.get("object", {}).get("sha")
        payload = {"ref": f"refs/heads/{new_branch}", "sha": sha}
        return self._request("POST", f"/repos/{repo_slug}/git/refs", payload=payload)

    def create_pull_request(
        self,
        repo_name: str,
        title: str,
        head_branch: str,
        base_branch: str = "main",
        body: str = "",
    ) -> Dict[str, Any]:
        repo_slug = repo_name if "/" in repo_name else f"{self.username}/{repo_name}"
        payload = {
            "title": title,
            "head": head_branch,
            "base": base_branch,
            "body": body,
        }
        return self._request("POST", f"/repos/{repo_slug}/pulls", payload=payload)

    def merge_pull_request(
        self,
        repo_name: str,
        pull_number: int,
        commit_message: Optional[str] = None,
    ) -> Dict[str, Any]:
        repo_slug = repo_name if "/" in repo_name else f"{self.username}/{repo_name}"
        payload = {
            "commit_message": commit_message or f"Merged PR #{pull_number}",
            "merge_method": "squash",
        }
        return self._request("PUT", f"/repos/{repo_slug}/pulls/{pull_number}/merge", payload=payload)
