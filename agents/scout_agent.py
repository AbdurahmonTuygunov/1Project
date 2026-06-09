import yt_dlp
import logging
import os
import time

logger = logging.getLogger(__name__)

class ViralContentScout:
    """
    Agent 1: The Viral Content Scout (Researcher)
    Role: Find the video with the highest viral potential from a given channel.
    """
    def __init__(self, download_dir="downloads"):
        self.download_dir = download_dir
        if not os.path.exists(self.download_dir):
            os.makedirs(self.download_dir)

    def scrape_channel(self, channel_url, max_videos=20):
        """
        Scrapes a YouTube channel for recent videos.
        Returns a list of dictionaries containing video metadata.
        """
        ydl_opts = {
            'extract_flat': 'in_playlist',
            'playlist_items': f'1-{max_videos}',
            'quiet': True,
        }

        logger.info(f"Scraping channel: {channel_url}")
        try:
            with yt_dlp.YoutubeDL(ydl_opts) as ydl:
                info = ydl.extract_info(channel_url, download=False)
                entries = info.get('entries', [])
                if not entries:
                    logger.warning("No entries found for channel.")
                return entries
        except Exception as e:
            logger.error(f"Failed to scrape channel {channel_url}: {e}")
            return []

    def get_video_stats(self, video_url):
        """Fetches detailed stats for a single video."""
        ydl_opts = {'quiet': True, 'skip_download': True}
        try:
            with yt_dlp.YoutubeDL(ydl_opts) as ydl:
                info = ydl.extract_info(video_url, download=False)
                return {
                    'id': info.get('id'),
                    'url': video_url,
                    'title': info.get('title'),
                    'view_count': info.get('view_count', 0),
                    'like_count': info.get('like_count', 0),
                    'comment_count': info.get('comment_count', 0),
                    'duration': info.get('duration', 0),
                    'upload_date': info.get('upload_date') # YYYYMMDD
                }
        except Exception as e:
            logger.error(f"Failed to fetch stats for {video_url}: {e}")
            return None

    def analyze_virality(self, channel_url, max_videos=10):
        """
        Analyzes recent videos to find the one with the highest viral potential.
        We'll use a simple metric: view_count (could be enhanced with age/velocity).
        """
        entries = self.scrape_channel(channel_url, max_videos)
        if not entries:
            return None

        candidates = []
        for entry in entries:
            url = entry.get('url')
            if url:
                # Resolve full URL if necessary
                if not url.startswith('http'):
                    url = f"https://www.youtube.com/watch?v={entry.get('id')}"
                stats = self.get_video_stats(url)
                if stats and stats['duration'] and stats['duration'] > 60: # Only consider videos > 60s
                    candidates.append(stats)

        if not candidates:
            logger.warning("No suitable candidates found (>60s duration).")
            return None

        # Sort by view count descending
        candidates.sort(key=lambda x: x.get('view_count', 0), reverse=True)
        best_candidate = candidates[0]
        logger.info(f"Selected best candidate: {best_candidate['title']} with {best_candidate['view_count']} views.")
        return best_candidate

    def download_video_and_transcript(self, video_url):
        """
        Downloads the video (up to 1080p) and its transcript (.vtt/.srt).
        Returns a dictionary with paths to the downloaded files.
        """
        output_template = os.path.join(self.download_dir, '%(id)s.%(ext)s')

        ydl_opts = {
            'format': 'bestvideo[ext=mp4][height<=1080]+bestaudio[ext=m4a]/best[ext=mp4]/best',
            'outtmpl': output_template,
            'writeautomaticsub': True,
            'writesubtitles': True,
            'subtitleslangs': ['en'],
            'subtitlesformat': 'vtt', # Better for FFmpeg hardcoding or conversion
            'quiet': True,
            'no_warnings': True,
        }

        logger.info(f"Downloading video and transcript for: {video_url}")
        try:
            with yt_dlp.YoutubeDL(ydl_opts) as ydl:
                info = ydl.extract_info(video_url, download=True)
                video_id = info.get('id')
                ext = info.get('ext', 'mp4')

                video_path = os.path.join(self.download_dir, f"{video_id}.{ext}")

                # yt-dlp might save subtitles as .en.vtt or .en.srt
                transcript_path = None
                for suffix in ['.en.vtt', '.en.srt', '.vtt', '.srt']:
                    potential_path = os.path.join(self.download_dir, f"{video_id}{suffix}")
                    if os.path.exists(potential_path):
                        transcript_path = potential_path
                        break

                if not transcript_path:
                    logger.warning("Transcript not found/downloaded. This may cause issues later.")

                return {
                    'video_path': video_path,
                    'transcript_path': transcript_path,
                    'video_id': video_id,
                    'title': info.get('title')
                }
        except Exception as e:
            logger.error(f"Download failed for {video_url}: {e}")
            return None
