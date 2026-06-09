import os
import logging
from dotenv import load_dotenv

from agents.scout_agent import ViralContentScout
from agents.editor_agent import MasterEditor
from agents.marketing_agent import MarketingExpert

# Configure logging
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(name)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

def main():
    load_dotenv()

    # Configuration
    # Fallback to a test API key or throw an error in real use
    gemini_api_key = os.environ.get("GEMINI_API_KEY", "DUMMY_KEY_FOR_TESTING")
    target_channel = os.environ.get("TARGET_CHANNEL", "https://www.youtube.com/@MrBeast") # Example channel

    # Initialize Directories
    downloads_dir = "downloads"
    output_dir = "output"
    backgrounds_dir = "background_gameplay"

    for d in [downloads_dir, output_dir, backgrounds_dir]:
        if not os.path.exists(d):
            os.makedirs(d)

    # Note: For testing, you'd want a dummy background video in `background_gameplay`
    # We will assume it might be empty for a dry-run and handle it gracefully

    try:
        # Initialize Agents
        logger.info("Initializing Agents...")
        scout = ViralContentScout(download_dir=downloads_dir)
        editor = MasterEditor(gemini_api_key=gemini_api_key, output_dir=output_dir, backgrounds_dir=backgrounds_dir)
        marketer = MarketingExpert(gemini_api_key=gemini_api_key)

        # Pipeline Execution
        logger.info("--- Phase 1: Scouting ---")
        entries = scout.scrape_channel(target_channel, max_videos=10)

        if not entries:
             logger.error("Scout failed to find any videos. Exiting pipeline.")
             return

        candidates = []
        for entry in entries:
             url = entry.get('url')
             if url:
                  if not url.startswith('http'):
                       url = f"https://www.youtube.com/watch?v={entry.get('id')}"
                  stats = scout.get_video_stats(url)
                  if stats and stats['duration'] and stats['duration'] > 60:
                       candidates.append(stats)

        candidates.sort(key=lambda x: x.get('view_count', 0), reverse=True)

        if not candidates:
             logger.warning("No suitable candidates found (>60s duration).")
             return

        pipeline_success = False

        for candidate in candidates:
             logger.info(f"Attempting to process candidate: {candidate['title']}")

             download_info = scout.download_video_and_transcript(candidate['url'])
             if not download_info or not download_info.get('video_path'):
                  logger.warning(f"Scout failed to download video {candidate['url']}. Moving to next candidate.")
                  continue

             video_path = download_info['video_path']
             transcript_path = download_info.get('transcript_path')

             logger.info("--- Phase 2: Editing ---")
             if not transcript_path:
                  logger.warning("No transcript available. Editor may have issues. Skipping to next candidate.")
                  continue

             final_video_path, segment_info = editor.produce_video(video_path, transcript_path)

             if not final_video_path:
                  logger.warning("Editor failed to produce the final video. Moving to next candidate.")
                  continue

             # Inject the video_id for deduplication
             segment_info['video_id'] = candidate['id']

             logger.info("--- Phase 3: Marketing & Distribution ---")
             success = marketer.distribute(final_video_path, segment_info)

             if success:
                 logger.info(f"Pipeline completed successfully for {candidate['title']}! ✅")
                 pipeline_success = True
                 break # We succeeded, stop iterating through candidates
             else:
                 logger.warning(f"Pipeline distribution failed for {candidate['title']}. Moving to next candidate. ❌")

        if not pipeline_success:
             logger.error("Pipeline exhausted all candidates without success.")

    except Exception as e:
        logger.critical(f"Critical pipeline error: {e}", exc_info=True)

if __name__ == "__main__":
    main()
