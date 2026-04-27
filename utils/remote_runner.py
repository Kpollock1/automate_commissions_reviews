import os
import sys
import paramiko
from dotenv import load_dotenv
from utils.logger import logger

load_dotenv()

class RemoteDoclingRunner:
    def __init__(self):
        self.host = os.getenv("REMOTE_HOST", "192.168.x.x")
        self.user = os.getenv("REMOTE_USER", "your-user")
        self.password = os.getenv("REMOTE_PASSWORD", "")
        self.remote_dir = os.getenv("REMOTE_DIR", "/home/your-user/docling_remote")
        
        self.ssh = paramiko.SSHClient()
        self.ssh.set_missing_host_key_policy(paramiko.AutoAddPolicy())
        
    def _connect(self):
        self.ssh.connect(self.host, username=self.user, password=self.password)
        
    def _close(self):
        self.ssh.close()

    def upload_processor(self, local_script_path: str):
        self._connect()
        sftp = self.ssh.open_sftp()
        remote_path = os.path.join(self.remote_dir, "remote_docling_processor.py")
        print(f"Uploading processor to {remote_path}...", file=sys.stderr)
        sftp.put(local_script_path, remote_path)
        sftp.close()
        self._close()

    def run_remote_conversion(self, local_pdf_path: str) -> str:
        self._connect()
        sftp = self.ssh.open_sftp()
        
        # Upload PDF
        pdf_name = os.path.basename(local_pdf_path)
        remote_pdf_path = os.path.join(self.remote_dir, f"temp_{pdf_name}")
        print(f"Uploading {pdf_name} to Fedora laptop...", file=sys.stderr)
        sftp.put(local_pdf_path, remote_pdf_path)
        sftp.close()
        
        # Run conversion
        print("Starting remote conversion on Fedora laptop (including OCR)...", file=sys.stderr)
        # Use single quotes for paths to prevent shell expansion issues (like parentheses)
        command = f"cd {self.remote_dir} && ./venv/bin/python3 remote_docling_processor.py '{remote_pdf_path}'"
        stdin, stdout, stderr = self.ssh.exec_command(command)
        
        markdown_output = stdout.read().decode()
        error_output = stderr.read().decode()
        exit_status = stdout.channel.recv_exit_status()
        
        # Cleanup PDF on remote
        self.ssh.exec_command(f"rm '{remote_pdf_path}'")
        self._close()
        
        if exit_status != 0:
            raise Exception(f"Remote conversion failed: {error_output}")
            
        return markdown_output
