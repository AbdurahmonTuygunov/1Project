import logging
import json
import google.generativeai as genai

logger = logging.getLogger(__name__)

class MarketingExpert:
    """
    Agent 3: The Marketing & Distribution Expert
    Role: Maximize reach, generate metadata, and execute auto-uploads.
    """
    def __init__(self, gemini_api_key):
        genai.configure(api_key=gemini_api_key)
        self.model = genai.GenerativeModel('gemini-1.5-flash')

    def generate_metadata(self, segment_info):
        """
        Uses Gemini to generate viral title, description, and hashtags based on the video context.
        """
        prompt = (
            "You are a viral social media manager for TikTok and YouTube Shorts. "
            "I have a video segment with the following context/clickbait title: "
            f"'{segment_info.get('clickbait_title', 'Viral Video')}'\n\n"
            "Generate a highly engaging TikTok/YT Shorts title, description, and exactly 5 viral hashtags. "
            "Return ONLY a JSON object with 'title', 'description', and 'hashtags' (as a list of strings). "
            "No markdown formatting or extra text."
        )

        try:
            response = self.model.generate_content(prompt)

            response_text = response.text.strip()
            if response_text.startswith("```json"):
                response_text = response_text[7:]
            if response_text.endswith("```"):
                response_text = response_text[:-3]

            data = json.loads(response_text)

            logger.info("Successfully generated metadata.")
            return {
                'title': data.get('title', 'Viral Video 😱'),
                'description': data.get('description', 'Wait for it...'),
                'hashtags': data.get('hashtags', ['#fyp', '#viral', '#trending', '#shorts', '#foryou'])
            }
        except Exception as e:
            logger.error(f"Failed to generate metadata: {e}")
            # Fallback metadata
            return {
                'title': f"{segment_info.get('clickbait_title', 'Viral Video')} 😱",
                'description': "Wait for the end! Drop a like and subscribe for more.",
                'hashtags': ['#fyp', '#viral', '#trending', '#shorts', '#foryou']
            }

    def upload_to_tiktok(self, video_path, metadata):
        """
        Uploads the video to TikTok using tiktok-uploader.
        """
        logger.info(f"Uploading {video_path} to TikTok...")
        description = f"{metadata['title']} {metadata['description']} " + " ".join(metadata['hashtags'])

        try:
            from tiktok_uploader.upload import upload_video
            import os
            # Use cookies.txt if it exists, otherwise just log that it's required
            if os.path.exists('cookies.txt'):
                 upload_video(video_path, description=description, cookies='cookies.txt')
                 logger.info(f"TikTok Upload SUCCESS: {description}")
                 return True
            else:
                 logger.warning("TikTok upload skipped: cookies.txt not found. Please provide cookies to enable real uploads.")
                 return False
        except Exception as e:
            logger.error(f"TikTok upload failed: {e}")
            return False

    def upload_to_youtube(self, video_path, metadata):
        """
        Uploads the video to YouTube Shorts using Google API Client.
        """
        logger.info(f"Uploading {video_path} to YouTube Shorts...")
        title = metadata['title'][:100] # YouTube title limit
        description = f"{metadata['description']}\n\n" + " ".join(metadata['hashtags'])

        try:
            import googleapiclient.discovery
            from google.oauth2.credentials import Credentials
            import os

            # Simple check if credentials exist
            if os.path.exists('youtube_credentials.json'):
                creds = Credentials.from_authorized_user_file('youtube_credentials.json', ['https://www.googleapis.com/auth/youtube.upload'])
                youtube = googleapiclient.discovery.build('youtube', 'v3', credentials=creds)

                request_body = {
                    'snippet': {
                        'title': title,
                        'description': description,
                        'tags': [t.replace('#', '') for t in metadata['hashtags']]
                    },
                    'status': {
                        'privacyStatus': 'private', # Default to private for safety
                        'selfDeclaredMadeForKids': False
                    }
                }

                from googleapiclient.http import MediaFileUpload
                media_file = MediaFileUpload(video_path)

                response = youtube.videos().insert(
                    part='snippet,status',
                    body=request_body,
                    media_body=media_file
                ).execute()

                logger.info(f"YouTube Upload SUCCESS: {title} (ID: {response.get('id')})")
                return True
            else:
                logger.warning("YouTube upload skipped: youtube_credentials.json not found. Please provide OAuth credentials to enable real uploads.")
                return False

        except Exception as e:
            logger.error(f"YouTube upload failed: {e}")
            return False

    def _log_upload(self, video_id, video_path):
        """Logs successful uploads to a file to prevent duplicates."""
        try:
            import os
            log_file = 'upload_history.log'
            mode = 'a' if os.path.exists(log_file) else 'w'
            with open(log_file, mode) as f:
                f.write(f"{video_id},{video_path}\n")
            logger.info(f"Logged upload for {video_id}")
        except Exception as e:
            logger.error(f"Failed to log upload: {e}")

    def _is_already_uploaded(self, video_id):
        """Checks if a video has already been uploaded."""
        try:
            import os
            log_file = 'upload_history.log'
            if not os.path.exists(log_file):
                return False

            with open(log_file, 'r') as f:
                history = f.read()
                return str(video_id) in history
        except Exception as e:
            logger.error(f"Failed to check upload history: {e}")
            return False

    def distribute(self, video_path, segment_info):
        """Main distribution pipeline."""
        if not video_path:
            logger.error("No video to distribute.")
            return False

        video_id = segment_info.get('video_id', os.path.basename(video_path))
        if self._is_already_uploaded(video_id):
            logger.warning(f"Video {video_id} has already been uploaded. Skipping to prevent duplicates.")
            return True # Consider it a success so the pipeline doesn't fail

        metadata = self.generate_metadata(segment_info)

        tiktok_success = self.upload_to_tiktok(video_path, metadata)
        yt_success = self.upload_to_youtube(video_path, metadata)

        if tiktok_success or yt_success:
            self._log_upload(video_id, video_path)
            logger.info("Distribution complete.")
            return True
        else:
            logger.error("Distribution failed on all platforms.")
            return False
