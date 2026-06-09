import os
import json
import logging
import google.generativeai as genai
from PIL import Image, ImageDraw, ImageFont
from utils.ffmpeg_utils import get_video_duration, select_background_video, create_split_screen_video

logger = logging.getLogger(__name__)

class MasterEditor:
    """
    Agent 2: The Master Editor (Video Production)
    Role: Create a highly engaging, retention-optimized vertical video (9:16)
    """
    def __init__(self, gemini_api_key, output_dir="output", backgrounds_dir="backgrounds"):
        self.output_dir = output_dir
        self.backgrounds_dir = backgrounds_dir
        if not os.path.exists(self.output_dir):
            os.makedirs(self.output_dir)

        genai.configure(api_key=gemini_api_key)
        # Use Gemini 1.5 Pro or Flash for text analysis
        self.model = genai.GenerativeModel('gemini-1.5-flash')

    def analyze_transcript(self, transcript_path):
        """
        Reads the transcript and asks Gemini to find a 60-70s viral segment.
        """
        if not transcript_path or not os.path.exists(transcript_path):
            logger.error("Transcript file not found.")
            return None

        try:
            with open(transcript_path, 'r', encoding='utf-8') as f:
                transcript_text = f.read()

            # Truncate if too long, though Gemini 1.5 handles huge context
            # Let's limit to maybe first 50k chars just in case
            transcript_text = transcript_text[:50000]

            prompt = (
                "You are an expert short-form video editor for TikTok and YouTube Shorts. "
                "Analyze the following video transcript. "
                "Find the single most hype, funny, or intense continuous segment lasting STRICTLY between 60 to 70 seconds. "
                "The duration MUST be over 60 seconds to qualify for TikTok Creator Rewards. "
                "Return ONLY a JSON object with the following keys and NO markdown formatting or extra text: \n"
                "- 'start_time' (float in seconds)\n"
                "- 'end_time' (float in seconds)\n"
                "- 'clickbait_title' (string, maximum 50 characters, super engaging)\n\n"
                f"Transcript:\n{transcript_text}"
            )

            logger.info("Sending transcript to Gemini API...")
            response = self.model.generate_content(prompt)

            # Clean up the response in case of markdown block
            response_text = response.text.strip()
            if response_text.startswith("```json"):
                response_text = response_text[7:]
            if response_text.endswith("```"):
                response_text = response_text[:-3]

            data = json.loads(response_text)

            # Validate output
            start_time = float(data.get('start_time', 0))
            end_time = float(data.get('end_time', 0))
            title = data.get('clickbait_title', "Wait for it...")

            duration = end_time - start_time
            if duration < 60 or duration > 75:
                logger.warning(f"Gemini returned segment length {duration}s, which is outside strict bounds. Adjusting...")
                end_time = start_time + 65 # Force 65 seconds

            logger.info(f"Selected segment: {start_time}s to {end_time}s. Title: {title}")
            return {
                'start_time': start_time,
                'end_time': end_time,
                'clickbait_title': title
            }

        except Exception as e:
            logger.error(f"Failed to analyze transcript with Gemini: {e}")
            return None

    def create_banner(self, text, output_path, width=1080, height=200):
        """
        Creates a banner image with text using Pillow.
        """
        try:
            # Create a yellow banner (common for clickbait)
            img = Image.new('RGBA', (width, height), color=(255, 204, 0, 255))
            draw = ImageDraw.Draw(img)

            # Try to load a thick font, fallback to default
            try:
                # Common system fonts - adjust for your OS or bundle a TTF
                font = ImageFont.truetype("arialbd.ttf", 60)
            except IOError:
                font = ImageFont.load_default()

            # Get text bounding box for centering
            bbox = draw.textbbox((0, 0), text, font=font)
            text_w = bbox[2] - bbox[0]
            text_h = bbox[3] - bbox[1]

            x = (width - text_w) / 2
            y = (height - text_h) / 2

            # Draw black outline
            outline_range = 3
            for adj_x in range(-outline_range, outline_range+1):
                for adj_y in range(-outline_range, outline_range+1):
                    draw.text((x+adj_x, y+adj_y), text, font=font, fill=(0, 0, 0, 255))

            # Draw white text
            draw.text((x, y), text, font=font, fill=(255, 255, 255, 255))

            img.save(output_path)
            return output_path
        except Exception as e:
            logger.error(f"Failed to create banner: {e}")
            return None

    def produce_video(self, video_path, transcript_path):
        """
        Main production pipeline.
        """
        segment_info = self.analyze_transcript(transcript_path)
        if not segment_info:
            logger.error("Could not determine segment. Falling back to first 65 seconds.")
            segment_info = {'start_time': 0, 'end_time': 65, 'clickbait_title': "Wait until the end!"}

        # Duration safety check
        real_duration = get_video_duration(video_path)
        if not real_duration:
            logger.error("Could not determine actual video duration. Aborting.")
            return None

        if segment_info['end_time'] > real_duration:
            logger.warning("Segment end time exceeds video duration. Clamping.")
            segment_info['end_time'] = real_duration
            segment_info['start_time'] = max(0, real_duration - 65)

        banner_path = os.path.join(self.output_dir, "banner.png")
        self.create_banner(segment_info['clickbait_title'], banner_path)

        bg_video = select_background_video(self.backgrounds_dir)

        output_video_path = os.path.join(self.output_dir, "output_ready.mp4")

        logger.info("Starting FFmpeg processing...")
        final_video = create_split_screen_video(
            main_video=video_path,
            start_time=segment_info['start_time'],
            end_time=segment_info['end_time'],
            background_video=bg_video,
            banner_image=banner_path,
            subtitles_file=transcript_path,
            output_path=output_video_path
        )

        if final_video:
            logger.info(f"Successfully created final video at {final_video}")
            return final_video, segment_info
        else:
            logger.error("FFmpeg processing failed.")
            return None, None
