# Oracle A1 VM retry runner

Tries continuously from 00:30 to 08:30 IST, about one request every 45 seconds, alternating 10 tries at 2 OCPU / 12 GB and 10 at 1 OCPU / 8 GB (Ubuntu 24.04, ap-mumbai-1).
A run started outside those hours does one cycle of 20 tries as a test.
Start it from cron-job.org with the crontab `30 0,4 * * *`, time zone Asia/Kolkata.
Once an A1 VM exists, emails you the SSH key and IP, then switches itself off.

## Setup

1. **Home region.** Always Free A1 only works in your home region. Check that Mumbai is marked "Home" in the console's region menu.
2. **Network.** Console > Networking > Virtual cloud networks > Start VCN Wizard > "VCN with Internet Connectivity".
   Open the **public** subnet and copy its OCID.
3. **API key.** Profile icon > My profile > API keys > Add API key > Generate, and download the private key.
   The preview shows `user`, `tenancy` and `fingerprint`.
4. **SSH key** (on your computer): `ssh-keygen -t ed25519 -f oci_vm`. You will paste `oci_vm.pub` below.
5. **GitHub.** Create a public repository. Upload `create_vm.py`, `send_email.py` and `README.md`, then use
   Add file > Create new file, name it `.github/workflows/oci-a1.yml`, and paste the workflow.
6. **Secrets.** Repo Settings > Secrets and variables > Actions > New repository secret:

| Secret | Value |
|---|---|
| OCI_USER_OCID | `user` from step 3 |
| OCI_TENANCY_OCID | `tenancy` from step 3 |
| OCI_FINGERPRINT | `fingerprint` from step 3 |
| OCI_PRIVATE_KEY | whole private key file, including BEGIN and END lines |
| OCI_SUBNET_OCID | from step 2 |
| SSH_PUBLIC_KEY | contents of `oci_vm.pub` |
| SSH_PRIVATE_KEY | whole `oci_vm` file, including BEGIN and END lines |
| GMAIL_ADDRESS | the Gmail address that sends and receives the key |
| GMAIL_APP_PASSWORD | 16-character app password (Google Account > Security, needs 2-Step Verification) |

If the repo already has `SMTP_USER` and `SMTP_PASS` (Gmail), skip the two `GMAIL_` secrets and add `KEY_MAIL_TO` with the address that should receive the key.

7. **Test.** Actions tab > Create OCI A1 VM > Run workflow. "out of capacity" lines mean the setup works.

## Connect
`ssh -i oci_vm ubuntu@<public IP from the console>`

Never commit either private key to the repository.
