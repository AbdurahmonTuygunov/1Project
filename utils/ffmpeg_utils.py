import subprocess
import json
import logging
import os
import random

logger = logging.getLogger(__name__)

def get_video_duration(video_path):
    """Uses ffprobe to get the exact duration of a video in seconds."""
    cmd = [
        "ffprobe",
        "-v", "error",
        "-show_entries", "format=duration",
        "-of", "default=noprint_wrappers=1:nokey=1",
        video_path
    ]
    try:
        result = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, check=True)
        return float(result.stdout.strip())
    except subprocess.CalledProcessError as e:
        logger.error(f"ffprobe failed for {video_path}: {e.stderr}")
        return None
    except ValueError:
        logger.error(f"Could not parse duration for {video_path}")
        return None

def select_background_video(background_dir):
    """Randomly selects a background video from the given directory."""
    if not os.path.exists(background_dir):
        logger.warning(f"Background directory {background_dir} does not exist.")
        return None

    videos = [f for f in os.listdir(background_dir) if f.endswith(('.mp4', '.mkv', '.webm'))]
    if not videos:
        logger.warning(f"No background videos found in {background_dir}.")
        return None

    return os.path.join(background_dir, random.choice(videos))

def create_split_screen_video(main_video, start_time, end_time, background_video, banner_image, subtitles_file, output_path):
    """
    Creates a split-screen video using FFmpeg.
    - Top 50%: Main video (cropped/scaled)
    - Bottom 50%: Background gameplay video
    - Top Banner: Overlaid static image
    - Subtitles: Hardcoded over the bottom/middle
    """
    duration = end_time - start_time
    bg_duration = get_video_duration(background_video) if background_video else 0

    # Calculate a random start time for the background video to make it unique
    bg_start_time = 0
    if bg_duration and bg_duration > duration:
        bg_start_time = random.uniform(0, bg_duration - duration)

    # To keep subtitles in sync without writing custom VTT parsers, we apply the
    # subtitles filter BEFORE trimming the stream.
    #
    # The filtergraph will:
    # 1. Burn subtitles onto the full video stream.
    # 2. Trim the video to the desired segment.
    # 3. Scale and crop to 1080x960 (top half).
    # 4. Prepare the background video (scale and crop to 1080x960).
    # 5. Stack them vertically.
    # 6. Overlay the banner.

    sub_path_escaped = str(subtitles_file).replace('\\', '\\\\').replace(':', '\\:').replace("'", "")

    inputs = ["-i", main_video]

    # To fix subtitle sync and cropping issues:
    # 1. Scale/crop properly: We want to center-crop whatever the video aspect ratio is
    #    into a 1080x960 box (top half of 1080x1920). Using `force_original_aspect_ratio=increase`
    #    ensures the video fills the 1080x960 area before cropping, preventing out-of-bounds errors.
    # 2. To avoid the `itsoffset` error (which does not exist in the subtitles filter),
    #    we do NOT reset the PTS in the filtergraph immediately.
    #    Instead, we apply the subtitles first while original PTS is intact, then trim.

    filter_complex = ""

    if subtitles_file:
         filter_complex += f"[0:v]subtitles='{sub_path_escaped}':force_style='Alignment=2,FontSize=24,MarginV=400,PrimaryColour=&H00FFFF&,OutlineColour=&H000000&,BorderStyle=1,Outline=2'[with_subs]; "
         main_vid_src = "[with_subs]"
    else:
         main_vid_src = "[0:v]"

    # Trim the video/audio AFTER subtitles are applied
    filter_complex += (
         f"{main_vid_src}trim=start={start_time}:end={end_time},setpts=PTS-STARTPTS,"
         f"scale=1080:960:force_original_aspect_ratio=increase,crop=1080:960,setsar=1[top]; "
         f"[0:a]atrim=start={start_time}:end={end_time},asetpts=PTS-STARTPTS[aout]; "
    )

    if background_video:
        inputs.extend(["-stream_loop", "-1", "-ss", str(bg_start_time), "-t", str(duration), "-i", background_video])
        filter_complex += (
            f"[1:v]scale=1080:960:force_original_aspect_ratio=increase,crop=1080:960,setsar=1[bottom]; "
            f"[top][bottom]vstack=inputs=2[stacked]; "
        )
        base_layer = "[stacked]"
        next_input_idx = 2
    else:
        filter_complex += f"[top]pad=1080:1920:(ow-iw)/2:0:color=black[padded]; "
        base_layer = "[padded]"
        next_input_idx = 1

    if banner_image:
        inputs.extend(["-i", banner_image])
        filter_complex += f"{base_layer}[{next_input_idx}:v]overlay=0:0[final]"
    else:
        filter_complex += f"{base_layer}copy[final]"

    cmd = [
        "ffmpeg", "-y",
    ] + inputs + [
        "-filter_complex", filter_complex,
        "-map", "[final]",
        "-map", "[aout]",
        "-c:v", "libx264",
        "-preset", "fast",
        "-crf", "23",
        "-c:a", "aac",
        "-b:a", "192k",
        output_path
    ]

    logger.info(f"Running FFmpeg command to create final video: {' '.join(cmd)}")

    try:
        subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, check=True)
        return output_path
    except subprocess.CalledProcessError as e:
        logger.error(f"FFmpeg failed:\n{e.stderr}")
        return None
