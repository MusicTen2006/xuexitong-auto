import time
import random
import os
from playwright.sync_api import sync_playwright
import logging

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

USERNAME = os.getenv("LEARNING_USERNAME")
PASSWORD = os.getenv("LEARNING_PASSWORD")
COURSE_URL = os.getenv("COURSE_URL")

def random_sleep(min_s=1, max_s=3):
    time.sleep(random.uniform(min_s, max_s))

def run():
    with sync_playwright() as p:
        browser = p.chromium.launch(
            headless=True,
            args=["--no-sandbox", "--disable-dev-shm-usage"]
        )
        ctx = browser.new_context(
            user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
        )
        page = ctx.new_page()

        try:
            logger.info("登录学习通")
            page.goto("https://passport2.chaoxing.com/login")
            random_sleep(2,4)
            page.fill("#phone", USERNAME)
            random_sleep()
            page.fill("#pwd", PASSWORD)
            random_sleep()
            page.click("#loginBtn")
            random_sleep(6,10)

            logger.info("进入课程")
            page.goto(COURSE_URL)
            random_sleep(6,12)

            while True:
                try:
                    iframe = page.frame_locator("iframe")
                    video = iframe.locator("video")
                    if video.count() > 0:
                        page.evaluate('''() => {
                            const v = document.querySelector('video');
                            if(v){ v.muted=true; v.playbackRate=2.0; v.play(); }
                        }''')
                        logger.info("播放中 2.0x")

                    random_sleep(30,60)

                    if iframe.locator(".finish-icon").count() > 0:
                        logger.info("本章完成 → 下一章")
                        iframe.locator(".next-btn").click()
                        random_sleep(5,9)
                except Exception as e:
                    logger.warning("异常跳过")
                    try:
                        iframe.locator(".next-btn").click()
                    except:
                        break
        except Exception as e:
            logger.error("出错: " + str(e))
        finally:
            browser.close()

if __name__ == "__main__":
    run()
