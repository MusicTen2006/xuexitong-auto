import time
import random
import os
import logging
from playwright.sync_api import sync_playwright, TimeoutError

# 日志强制刷新配置，解决GitHub日志截断问题
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(levelname)s - %(message)s",
    handlers=[logging.StreamHandler()]
)
logger = logging.getLogger(__name__)
for handler in logger.handlers:
    handler.flush = lambda: None

# 环境变量读取
USERNAME = os.getenv("LEARNING_USERNAME")
PASSWORD = os.getenv("LEARNING_PASSWORD")
COURSE_URL = os.getenv("COURSE_URL")

def random_sleep(min_s: float = 1, max_s: float = 3):
    sleep_time = random.uniform(min_s, max_s)
    time.sleep(sleep_time)

def wait_page_stable(page, timeout: int = 8000):
    try:
        page.wait_for_load_state("networkidle", timeout=timeout)
    except TimeoutError:
        logger.warning("页面加载超时，继续执行")
    random_sleep(1, 2)

def run():
    max_retry = 3
    current_retry = 0

    while current_retry < max_retry:
        logger.info(f"第{current_retry+1}次启动刷课任务")
        try:
            with sync_playwright() as p:
                browser = p.chromium.launch(
                    headless=True,
                    args=[
                        "--no-sandbox",
                        "--disable-dev-shm-usage",
                        "--disable-blink-features=AutomationControlled"
                    ]
                )
                context = browser.new_context(
                    user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130.0.0.0 Safari/537.36",
                    viewport={"width": 1280, "height": 720},
                    locale="zh-CN"
                )
                context.add_init_script("""
                    Object.defineProperty(navigator, 'webdriver', {get: () => undefined});
                    window.navigator.chrome = { runtime: {} };
                """)
                page = context.new_page()
                page.set_default_timeout(15000)

                # 登录流程
                logger.info("开始登录学习通")
                page.goto("https://passport2.chaoxing.com/login", wait_until="networkidle")
                wait_page_stable(page)
                
                page.fill("#phone", USERNAME)
                random_sleep()
                page.fill("#pwd", PASSWORD)
                random_sleep()
                page.click("#loginBtn")
                wait_page_stable(page, timeout=10000)
                logger.info("登录流程执行完成")

                # 进入课程
                logger.info("进入目标课程")
                page.goto(COURSE_URL, wait_until="networkidle")
                wait_page_stable(page, timeout=12000)
                logger.info("课程页面加载完成，进入刷课循环")

                # 刷课主循环
                chapter_count = 0
                max_chapter = 200
                while chapter_count < max_chapter:
                    chapter_count += 1
                    logger.info(f"开始处理第{chapter_count}个章节")

                    try:
                        # 适配多层iframe嵌套
                        outer_iframe = page.frame_locator("iframe").first
                        video_iframe = outer_iframe.frame_locator("iframe").first

                        # 检测视频元素
                        video_element = video_iframe.locator("video")
                        if video_element.count() > 0:
                            logger.info("检测到视频元素，开始播放配置")
                            # 视频播放配置
                            page.evaluate("""() => {
                                const outerIframe = document.querySelector('iframe');
                                if(!outerIframe) return;
                                const innerIframe = outerIframe.contentDocument.querySelector('iframe');
                                if(!innerIframe) return;
                                const video = innerIframe.contentDocument.querySelector('video');
                                if(video){
                                    video.muted = true;
                                    video.playbackRate = 1.8;
                                    video.play();
                                }
                            }""")
                            logger.info("视频已启动，倍速1.8x")

                            # 播放状态轮询检测
                            play_check_count = 0
                            max_play_check = 120
                            while play_check_count < max_play_check:
                                play_check_count += 1
                                try:
                                    # 检测是否播放完成
                                    is_ended = page.evaluate("""() => {
                                        const outerIframe = document.querySelector('iframe');
                                        if(!outerIframe) return true;
                                        const innerIframe = outerIframe.contentDocument.querySelector('iframe');
                                        if(!innerIframe) return true;
                                        const video = innerIframe.contentDocument.querySelector('video');
                                        return video ? video.ended : true;
                                    }""")
                                    if is_ended:
                                        logger.info("当前视频播放完成")
                                        break
                                    random_sleep(10, 15)
                                except Exception:
                                    random_sleep(5, 8)
                        else:
                            logger.info("当前章节无视频，跳过")

                        # 切换下一章
                        logger.info("尝试切换下一章")
                        next_btn = video_iframe.locator(".next-btn, [title='下一节']").first
                        if next_btn.is_visible():
                            next_btn.click()
                            wait_page_stable(page)
                            logger.info("成功切换到下一章节")
                        else:
                            logger.info("无下一章按钮，所有课程刷取完成")
                            browser.close()
                            return

                    except TimeoutError:
                        logger.warning("章节处理超时，刷新页面重试")
                        page.reload()
                        wait_page_stable(page)
                    except Exception as e:
                        logger.error(f"章节处理异常: {str(e)}")
                        random_sleep(5, 10)

                browser.close()
                logger.info("刷课任务正常结束")
                return

        except Exception as e:
            logger.error(f"任务全局异常: {str(e)}")
            current_retry += 1
            random_sleep(10, 15)

    logger.error(f"任务重试{max_retry}次后失败，退出")

if __name__ == "__main__":
    run()
