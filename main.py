import time
import random
import os
import logging
from playwright.sync_api import sync_playwright, TimeoutError

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(levelname)s - %(message)s"
)
logger = logging.getLogger(__name__)

USERNAME = os.getenv("LEARNING_USERNAME")
PASSWORD = os.getenv("LEARNING_PASSWORD")
COURSE_URL = os.getenv("COURSE_URL")

def random_sleep(min_s: float = 1, max_s: float = 3):
    time.sleep(random.uniform(min_s, max_s))

def wait_page_stable(page, timeout: int = 3000):
    page.wait_for_load_state("networkidle", timeout=timeout)
    random_sleep(1, 2)

def turn_to_third_page(page):
    """专属规则：自动翻到第3页才是视频任务点"""
    logger.info("开始检测章节分页，准备跳转到第3页...")
    try:
        # 定位分页按钮 1 2 3
        for _ in range(5):
            page.evaluate('''()=>{
                let p3 = Array.from(document.querySelectorAll(".page-num,.pager-num,.el-page-item"))
                .find(el=>el.innerText.trim()==="3");
                if(p3) p3.click();
            }''')
            random_sleep(2,3)
            # 判断是否已经在第三页
            current = page.evaluate('''()=>{
                let cur = document.querySelector(".page-num.active,.pager-num.active,.el-page-item.active");
                return cur ? cur.innerText.trim() : "";
            }''')
            if current == "3":
                logger.info("✅ 已精准跳转到第3页，进入视频任务点页面")
                return True
        logger.warning("分页跳转重试多次，继续执行")
        return True
    except Exception as e:
        logger.error("分页跳转异常，直接进入视频检测")
        return False

def run():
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
        """)
        page = context.new_page()

        try:
            logger.info("开始登录学习通")
            page.goto("https://passport2.chaoxing.com/login")
            wait_page_stable(page)
            
            page.fill("#phone", USERNAME)
            random_sleep()
            page.fill("#pwd", PASSWORD)
            random_sleep()
            page.click("#loginBtn")
            wait_page_stable(page, timeout=8000)
            logger.info("登录成功")

            logger.info("进入目标课程页面")
            page.goto(COURSE_URL)
            wait_page_stable(page, timeout=10000)
            logger.info("课程页面加载完成，启动智能刷课循环")

            while True:
                try:
                    # 关键：先跳转到第3页
                    turn_to_third_page(page)
                    random_sleep(3,5)

                    # 穿透iframe找视频
                    outer_iframe = page.frame_locator("iframe[class*='ans-iframe']")
                    video_iframe = outer_iframe.frame_locator("iframe")
                    
                    video_iframe.locator("video").wait_for(timeout=15000)
                    
                    # 静音+倍速播放
                    page.evaluate("""() => {
                        try{
                            let iframe = document.querySelector('iframe');
                            let v = iframe.contentDocument.querySelector('video');
                            if(v){
                                v.muted = true;
                                v.playbackRate = 1.5;
                                v.play();
                                console.log("第三页视频开始播放");
                            }
                        }catch(e){}
                    }""")
                    logger.info("✅ 第三页视频任务点播放中（1.5倍速）")

                    random_sleep(40, 60)

                    # 检测任务点完成
                    finish_icon = video_iframe.locator(".finish-icon, .video-finish, .task compleated")
                    if finish_icon.is_visible(timeout=2000):
                        logger.info("📌 当前章节第三页任务点已完成，准备切换下一章")
                        try:
                            next_btn = video_iframe.locator(".next-btn, [title='下一节']")
                            if next_btn.is_visible():
                                next_btn.click()
                                wait_page_stable(page)
                            else:
                                logger.info("🎉 全部课程任务点已刷完")
                                break
                        except:
                            logger.info("无下一章，刷课结束")
                            break

                except TimeoutError:
                    logger.warning("⚠️ 页面加载超时，刷新重试")
                    page.reload()
                    wait_page_stable(page)
                except Exception as e:
                    logger.error(f"循环异常：{str(e)}，继续下一轮")
                    random_sleep(5, 10)

        except Exception as e:
            logger.error(f"全局异常：{str(e)}")
        finally:
            browser.close()
            logger.info("本轮云端刷课任务结束")

if __name__ == "__main__":
    run()
