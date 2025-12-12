from flask import Flask, request, send_file, render_template_string, redirect, url_for, flash
import subprocess
import tempfile
import os
import shlex
import uuid

app = Flask(__name__)
app.secret_key = "replace-with-a-strong-secret"  # ganti untuk produksi

# Minimal HTML UI
INDEX_HTML = """
<!doctype html>
<title>Downloader</title>
<h2>Simple Video/Audio Downloader (yt-dlp + ffmpeg)</h2>
<form method="post" action="/download">
  <label>URL: <input name="url" required style="width:60%"></label><br><br>
  <label>Output format:
    <select name="format">
      <option value="mp4">MP4 (video)</option>
      <option value="mp3">MP3 (audio)</option>
      <option value="wav">WAV (audio)</option>
      <option value="ogg">OGG (audio)</option>
    </select>
  </label><br><br>
  <label>Video quality (applies for video formats):
    <select name="quality">
      <option value="highest">Highest</option>
      <option value="medium">Medium (<=720p)</option>
    </select>
  </label><br><br>
  <button type="submit">Download</button>
</form>
<p style="color:gray">Catatan: mendukung YouTube, Instagram, TikTok dan banyak situs lain yang didukung yt-dlp.</p>
{% with messages = get_flashed_messages() %}
  {% if messages %}
    <ul>
    {% for m in messages %}
      <li style="color:red">{{ m }}</li>
    {% endfor %}
    </ul>
  {% endif %}
{% endwith %}
"""

def run_subprocess(cmd, cwd=None):
    """Run a subprocess, raise subprocess.CalledProcessError on failure."""
    completed = subprocess.run(cmd, shell=False, cwd=cwd, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    if completed.returncode != 0:
        raise RuntimeError(f"Command failed: {' '.join(cmd)}\nStdout: {completed.stdout.decode(errors='ignore')}\nStderr: {completed.stderr.decode(errors='ignore')}")
    return completed

@app.route("/", methods=["GET"])
def index():
    return render_template_string(INDEX_HTML)

@app.route("/download", methods=["POST"])
def download():
    url = request.form.get("url", "").strip()
    out_format = request.form.get("format", "mp4")
    quality = request.form.get("quality", "highest")

    if not url:
        flash("URL diperlukan.")
        return redirect(url_for("index"))

    # create temp working dir
    workdir = tempfile.mkdtemp(prefix="dl_")
    try:
        # create a unique filename base
        uid = uuid.uuid4().hex
        output_template = os.path.join(workdir, f"{uid}.%(ext)s")

        # prepare yt-dlp command depending on format
        # Sanity: use full paths for temp files
        if out_format == "mp4":
            # choose video format selection: highest or medium (<=720p)
            if quality == "highest":
                format_selector = "bestvideo+bestaudio/best"
            else:  # medium
                format_selector = "bestvideo[height<=720]+bestaudio/best[height<=720]/best[height<=720]/best"
            cmd = [
                "yt-dlp",
                "-f", format_selector,
                "-o", output_template,
                "--merge-output-format", "mp4",
                url
            ]
            # run yt-dlp
            run_subprocess(cmd, cwd=workdir)
            # find downloaded file (mp4)
            files = [f for f in os.listdir(workdir) if f.endswith(".mp4")]
            if not files:
                raise RuntimeError("Tidak menemukan file mp4 setelah yt-dlp.")
            file_path = os.path.join(workdir, files[0])
            send_name = files[0]

        else:
            # audio extraction to mp3/wav/ogg using yt-dlp + ffmpeg
            # yt-dlp can extract audio and convert automatically
            audio_format = out_format  # mp3, wav, ogg
            cmd = [
                "yt-dlp",
                "--extract-audio",
                "--audio-format", audio_format,
                "--audio-quality", "0",   # best
                "-o", output_template,
                url
            ]
            run_subprocess(cmd, cwd=workdir)
            # find file with desired extension
            ext = audio_format
            files = [f for f in os.listdir(workdir) if f.lower().endswith(f".{ext}")]
            if not files:
                # fallback: check common audio extensions
                possible = [f for f in os.listdir(workdir) if any(f.lower().endswith(s) for s in (".m4a", ".webm", ".mp3", ".wav", ".ogg"))]
                if not possible:
                    raise RuntimeError("Tidak menemukan file audio setelah yt-dlp.")
                file_path = os.path.join(workdir, possible[0])
                send_name = possible[0]
            else:
                file_path = os.path.join(workdir, files[0])
                send_name = files[0]

        # return file as attachment
        return send_file(file_path, as_attachment=True, download_name=send_name)

    except Exception as e:
        flash(f"Gagal: {str(e)}")
        return redirect(url_for("index"))
    finally:
        # cleanup: keep files for a short time would be ideal; here we try best-effort remove
        try:
            for f in os.listdir(workdir):
                try:
                    os.remove(os.path.join(workdir, f))
                except Exception:
                    pass
            os.rmdir(workdir)
        except Exception:
            pass

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000, debug=True)
