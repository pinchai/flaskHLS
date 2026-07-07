from flask import Flask, render_template, request, redirect, url_for, send_from_directory
import os
import uuid
import subprocess

app = Flask(__name__)

UPLOAD_FOLDER = "static/uploads"
HLS_FOLDER = "static/hls"

os.makedirs(UPLOAD_FOLDER, exist_ok=True)
os.makedirs(HLS_FOLDER, exist_ok=True)

app.config["MAX_CONTENT_LENGTH"] = 1024 * 1024 * 1024  # 1 GB


@app.route("/")
def index():
    return render_template("index.html")


@app.route("/upload", methods=["POST"])
def upload():
    if "video" not in request.files:
        return "No video file", 400

    video = request.files["video"]

    if video.filename == "":
        return "No selected file", 400

    video_id = str(uuid.uuid4())

    input_path = os.path.join(
        UPLOAD_FOLDER,
        f"{video_id}.mp4"
    )

    output_folder = os.path.join(
        HLS_FOLDER,
        video_id
    )

    os.makedirs(output_folder, exist_ok=True)

    video.save(input_path)

    # 1. Generate 16-byte random key and write to static/hls/<video_id>/video.key
    key_path = os.path.join(output_folder, "video.key")
    key = os.urandom(16)
    with open(key_path, "wb") as key_file:
        key_file.write(key)

    # 2. Create temporary key info file with relative URL
    key_info_path = os.path.join(output_folder, "key_info.txt")
    key_url = f"/key/{video_id}"
    with open(key_info_path, "w") as key_info_file:
        key_info_file.write(f"{key_url}\n")
        key_info_file.write(f"{key_path}\n")

    playlist_path = os.path.join(
        output_folder,
        "playlist.m3u8"
    )

    segment_pattern = os.path.join(
        output_folder,
        "segment_%03d.ts"
    )

    # 3. Configure FFmpeg command with -hls_key_info_file
    command = [
        "ffmpeg",
        "-i", input_path,

        "-c:v", "libx264",
        "-c:a", "aac",

        "-preset", "fast",
        "-crf", "23",

        "-hls_time", "6",
        "-hls_playlist_type", "vod",

        "-hls_key_info_file", key_info_path,

        "-hls_segment_filename",
        segment_pattern,

        playlist_path
    ]

    try:
        subprocess.run(command, check=True)
    finally:
        # 4. Clean up temporary key_info.txt file
        if os.path.exists(key_info_path):
            try:
                os.remove(key_info_path)
            except Exception as e:
                print(f"Error removing temporary key info file: {e}")

    return redirect(
        url_for("player", video_id=video_id)
    )


@app.route("/player/<video_id>")
def player(video_id):
    hls_url = url_for(
        "static",
        filename=f"hls/{video_id}/playlist.m3u8"
    )

    return render_template(
        "player.html",
        hls_url=hls_url
    )


# 5. Endpoint to serve the AES decryption key
@app.route("/key/<video_id>")
def get_key(video_id):
    video_folder = os.path.join(HLS_FOLDER, video_id)
    if os.path.exists(os.path.join(video_folder, "video.key")):
        return send_from_directory(video_folder, "video.key", mimetype="application/octet-stream")
    return "Key not found", 404


if __name__ == "__main__":
    app.run(debug=True)