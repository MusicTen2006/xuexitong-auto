import time
import random
import os
import logging
from playwright.sync_api import sync_playwright, TimeoutError

# 日志配置
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(levelname)s - %(message)s"
)
logger = logging.getLogger(__name__)

# 环境变量读取
USERNAME = os.getenv("LEARNING_USERNAME")
PASSWORD = os.getenv("LEARNING_PASSWORD")
COURSE_URL = os.getenv("COURSE_URL")

# 随机延时（模拟人工操作，防检测）
def random_sleep(min_s: float = 1, max_s: float = 3):
    time.sleep(random.uniform(min_s, max_s))

# 页面稳定等待
def wait_page_stable(page, timeout: int = 3000):
    page.wait_for_load_state("networkidle", timeout=timeout)
    random_sleep(1, 2)

def run():
    with sync_playwright() as p:
        # 浏览器启动配置（防检测关键参数）
        browser = p.chromium.launch(
            headless=True,
            args=[
                "--no-sandbox",
                "--disable-dev-shm-usage",
                "--disable-blink-features=AutomationControlled"
            ]
        )
        # 浏览器上下文伪装
        context = browser.new_context(
            user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130.0.0.0 Safari/537.36",
            viewport={"width": 1280, "height": 720},
            locale="zh-CN"
        )
        # 隐藏自动化特征
        context.add_init_script("""
            Object.defineProperty(navigator, 'webdriver', {get: () => undefined});
        """)
        page = context.new_page()

        try:
            # ---------------------- 1. 登录环节 ----------------------
            logger.info("开始登录学习通")
            page.goto("https://passport2.chaoxing.com/login")
            wait_page_stable(page)
            
            # 账号密码输入
            page.fill("#phone", USERNAME)
            random_sleep()
            page.fill("#pwd", PASSWORD)
            random_sleep()
            page.click("#loginBtn")
            wait_page_stable(page, timeout=8000)
            logger.info("登录成功")

            # ---------------------- 2. 进入课程 ----------------------
            logger.info("进入目标课程页面")
            page.goto(COURSE_URL)
            wait_page_stable(page, timeout=10000)
            logger.info("课程页面加载完成，开始刷课循环")

            # ---------------------- 3. 核心刷课循环 ----------------------
            while True:
                try:
                    # 穿透多层iframe定位视频
                    # 第一层iframe：课程容器
                    outer_iframe = page.frame_locator("iframe[class*='ans-iframe']")
                    # 第二层iframe：视频播放容器
                    video_iframe = outer_iframe.frame_locator("iframe")
                    
                    # 等待视频加载
                    video_iframe.locator("video").wait_for(timeout=15000)
                    
                    # 视频播放配置（静音+倍速）
                    page.evaluate("""() => {
                        const video = document.querySelector('iframe').contentDocument.querySelector('video');
                        if (video) {
                            video.muted = true;
                            video.playbackRate = 2.0;
                            video.play();
                            console.log("视频开始播放，倍速2.0x");
                        }
                    }""")
                    logger.info("✅ 视频播放中 | 倍速：2.0x")

                    # 每30秒检测一次播放状态
                    random_sleep(30, 45)

                    # 检测章节是否完成
                    finish_icon = video_iframe.locator(".finish-icon, .video-finish")
                    if finish_icon.is_visible(timeout=2000):
                        logger.info("📌 当前章节已完成，切换下一章")
                        # 点击下一章
                        next_btn = video_iframe.locator(".next-btn, [title='下一节']")
                        if next_btn.is_visible():
                            next_btn.click()
                            wait_page_stable(page)
                        else:
                            logger.info("🎉 所有课程刷完，脚本结束")
                            break

                except TimeoutError:
                    logger.warning("⚠️ 页面加载超时，刷新页面继续")
                    page.reload()
                    wait_page_stable(page)
                except Exception as e:
                    logger.error(f"❌ 循环异常：{str(e)}，继续下一轮")
                    random_sleep(5, 10)

        except Exception as e:
            logger.error(f"💥 全局运行异常：{str(e)}")
        finally:
            browser.close()
            logger.info("浏览器已关闭，本轮任务结束")

if __name__ == "__main__":
    run()
