"""Explicit FTPS. The login directory already IS public_html/column."""
from ftplib import FTP_TLS, error_perm
import os
from pathlib import Path
import re
import ssl
import sys


def payload(folder, mode):
    if mode not in ("test", "publish"):
        raise ValueError("不明な実行モードです")
    if (not folder.is_dir() or folder.is_symlink() or folder.name != "column"
            or folder.resolve().is_relative_to(Path(__file__).resolve().parents[2])):
        raise ValueError("リポジトリ外の本番生成先が必要です")
    files = {}
    for path in folder.rglob("*"):
        name = path.relative_to(folder).as_posix()
        if path.is_symlink():
            raise ValueError("シンボリックリンクは送信できません")
        if path.is_dir():
            continue
        if not path.is_file() or not re.fullmatch(
                r"(?:[a-z0-9-]+/){0,2}index\.html|column\.css|sitemap\.xml", name):
            raise ValueError("送信対象外のファイルがあります")
        if b"noindex" in path.read_bytes().lower():
            raise ValueError("noindex を検出しました")
        files[name] = path
    if mode == "publish" and (not any(name.count("/") == 2 for name in files)
                              or not {"index.html", "column.css", "sitemap.xml"} <= files.keys()):
        raise ValueError("対象記事がないか本番ファイルが不足しています")
    return files


def upload(ftp, files):
    created = set()
    # Publish articles before their listings and the sitemap last. Stay at login root.
    for name in sorted(files, key=lambda n: (n == "sitemap.xml", n != "column.css", -n.count("/"), n)):
        parts = name.split("/")
        for depth in range(1, len(parts)):
            directory = "/".join(parts[:depth])
            if directory not in created:
                try:
                    ftp.mkd(directory)
                except error_perm as error:
                    # 550 is also returned for an existing directory. STOR must still succeed.
                    if not str(error).startswith("550"):
                        raise
                created.add(directory)
        with files[name].open("rb") as stream:
            ftp.storbinary("STOR " + name, stream)
        print(f"送信完了: {name}")


def run(mode, folder):
    files = payload(folder, mode)
    if not all(os.environ.get("XSERVER_FTP_" + key) for key in ("HOST", "USER", "PASSWORD")):
        raise SystemExit("GitHub Secrets の接続設定が不足しています")
    step = "FTPS 接続・証明書検証"
    try:
        with FTP_TLS(context=ssl.create_default_context(), timeout=30) as ftp:
            ftp.connect(os.environ["XSERVER_FTP_HOST"], 21)
            ftp.auth()
            print("FTPS 接続・証明書検証に成功しました")
            step = "FTPS ログイン"
            ftp.login(os.environ["XSERVER_FTP_USER"], os.environ["XSERVER_FTP_PASSWORD"])
            print("FTPS ログインに成功しました")
            step = "データ通信の暗号化"
            ftp.prot_p()
            if mode == "test":
                print("テスト実行完了。ファイル送信・フォルダ作成・削除はありません。")
                return
            step = "ファイル送信"
            upload(ftp, files)
    except Exception:
        # Raw FTP responses and TLS exceptions can contain identifying connection data.
        raise SystemExit(f"{step}に失敗しました。接続情報保護のため応答は表示しません。") from None


if __name__ == "__main__":
    run(sys.argv[1], Path(os.environ["RUNNER_TEMP"]) / "relial-production/column")
