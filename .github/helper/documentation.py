import os
import sys
from urllib.parse import urlparse

import requests


def uri_validator(x):
	result = urlparse(x)
	return all([result.scheme, result.netloc, result.path])


# this repository (e.g. dreambox-group/hrms), not upstream frappe/hrms
REPO = os.environ.get("GITHUB_REPOSITORY", "frappe/hrms")


def docs_link_exists(body):
	for line in body.splitlines():
		for word in line.split():
			if word.startswith("http") and uri_validator(word):
				parsed_url = urlparse(word)
				if parsed_url.netloc == "github.com":
					parts = parsed_url.path.split("/")
					if len(parts) >= 5 and "/".join(parts[1:3]).lower() == REPO.lower():
						return True
				elif parsed_url.netloc == "docs.frappe.io":
					return True


if __name__ == "__main__":
	pr = sys.argv[1]
	headers = {"Authorization": f"Bearer {token}"} if (token := os.environ.get("GITHUB_TOKEN")) else {}
	response = requests.get(f"https://api.github.com/repos/{REPO}/pulls/{pr}", headers=headers, timeout=30)

	if response.ok:
		payload = response.json()
		title = (payload.get("title") or "").lower().strip()
		head_sha = (payload.get("head") or {}).get("sha")
		body = (payload.get("body") or "").lower()

		if title.startswith("feat") and head_sha and "no-docs" not in body and "backport" not in body:
			if docs_link_exists(body):
				print("Documentation Link Found. You're Awesome! 🎉")

			else:
				print("Documentation Link Not Found! ⚠️")
				sys.exit(1)

		else:
			print("Skipping documentation checks... 🏃")
	else:
		print(f"Could not read pull request {pr} of {REPO}: {response.status_code}")
		sys.exit(1)
