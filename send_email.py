"""Email yourself the SSH key and the new VM's public IP."""
import os
import smtplib
import time
from email.message import EmailMessage

import oci

from create_vm import SHAPE, env


def public_ip():
    tenancy = env("OCI_TENANCY_OCID")
    config = {
        "user": env("OCI_USER_OCID"),
        "tenancy": tenancy,
        "fingerprint": env("OCI_FINGERPRINT"),
        "key_content": env("OCI_PRIVATE_KEY"),
        "region": env("OCI_REGION"),
    }
    compute = oci.core.ComputeClient(config)
    network = oci.core.VirtualNetworkClient(config)
    for _ in range(20):  # up to about 5 minutes
        try:
            for i in compute.list_instances(tenancy).data:
                if i.shape == SHAPE and i.lifecycle_state == "RUNNING":
                    for a in compute.list_vnic_attachments(tenancy, instance_id=i.id).data:
                        ip = network.get_vnic(a.vnic_id).data.public_ip
                        if ip:
                            return ip
        except (oci.exceptions.ServiceError, oci.exceptions.RequestException):
            pass
        time.sleep(15)
    return None


def main():
    address = env("GMAIL_ADDRESS")
    password = env("GMAIL_APP_PASSWORD").replace(" ", "")
    key = env("SSH_PRIVATE_KEY").replace("\r\n", "\n") + "\n"
    ip = public_ip() or "<see the Oracle console>"

    msg = EmailMessage()
    msg["From"] = address
    msg["To"] = os.environ.get("KEY_MAIL_TO", "").strip() or address
    msg["Subject"] = "Your Oracle VM is ready"
    msg.set_content(
        f"Public IP: {ip}\n\n"
        "Save the attached file as oci_vm, then run:\n"
        f"ssh -i oci_vm ubuntu@{ip}\n")
    msg.add_attachment(key.encode(), maintype="application",
                       subtype="octet-stream", filename="oci_vm")
    with smtplib.SMTP_SSL("smtp.gmail.com", 465, timeout=60) as smtp:
        smtp.login(address, password)
        smtp.send_message(msg)
    print("Email sent.")


if __name__ == "__main__":
    main()
