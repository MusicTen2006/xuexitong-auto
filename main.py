import time
import random
import os
import logging
from playwright.sync_api import sync_playwright, TimeoutError

# 日志配置（更详细，方便你排查每一步）
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(levelname)s - %(message)s"
)
logger = logging.getLogger(__name__)

# 环境变量读取
USERNAME = os.getenv("LEARNING_USERNAME")
PASSWORD = os.getenv("LEARNING_PASSWORD")
COURSE_URL = os.getenv("COURSE_URL")

# 随机延时（模拟人工，防检测核心）
def random_sleep(min_s: float = 1, max_s: float = 4):
    time.sleep(random.uniform(min_s, max_s))

# 页面稳定等待（解决元素未渲染就查找的问题）
def wait_page_stable(page, timeout: int = 8000):
    try:
        page.wait_for_load_state("networkidle", timeout=timeout)
        page.wait_for_load_state("domcontentloaded", timeout=timeout)
    except:
        pass
    random_sleep(2, 3)

def run():
    with sync_playwright() as p:
        # 浏览器启动配置（防检测+适配云端环境）
        browser = p.chromium.launch(
            headless=True,
            args=[
                "--no-sandbox",
                "--disable-dev-shm-usage",
                "--disable-blink-features=AutomationControlled",
                "--disable-web-security",
                "--disable-features=IsolateOrigins,site-per-process"
            ]
        )
        # 浏览器上下文完全模拟真人Windows Chrome
        context = browser.new_context(
            user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130.0.0.0 Safari/537.36",
            viewport={"width": 1920, "height": 1080},
            locale="zh-CN",
            ignore_https_errors=True
        )
        # 隐藏自动化特征，绕过学习通检测
        context.add_init_script("""
            Object.defineProperty(navigator, 'webdriver', {get: () => undefined});
            Object.defineProperty(navigator, 'plugins', {get: () => [1,2,3,4,5]});
            Object.defineProperty(navigator, 'languages', {get: () => ['zh-CN', 'zh']});
            window.chrome = {runtime: {}};
        """)
        page = context.new_page()
        # 超时全局设置
        page.set_default_timeout(30000)

        try:
            # ====================== 1. 登录环节（适配深职院跳转） ======================
            logger.info("===== 开始登录学习通 =====")
            # 先跳登录页，避免深职院域名跳转拦截
            page.goto("https://passport2.chaoxing.com/login?fid=&refer=https://mooc.istudy.szpu.edu.cn/")
            wait_page_stable(page)
            
            # 账号密码输入（模拟真人输入节奏）
            page.fill("#phone", USERNAME)
            random_sleep()
            page.fill("#pwd", PASSWORD)
            random_sleep()
            # 点击登录
            page.click("#loginBtn")
            wait_page_stable(page, timeout=10000)
            logger.info("✅ 登录成功")

            # ====================== 2. 进入目标课程页面 ======================
            logger.info("===== 进入目标课程 =====")
            page.goto(COURSE_URL)
            wait_page_stable(page, timeout=15000)
            logger.info("✅ 课程首页加载完成，开始定位目录与任务点")

            # ====================== 3. 核心适配：深职院目录&任务点定位 ======================
            # 重试计数，避免死循环
            retry_count = 0
            max_retry = 5

            while retry_count < max_retry:
                # 先定位左侧目录容器（适配深职院2种常见目录结构）
                catalog_container = None
                catalog_selectors = [
                    "#coursetree",  # 深职院定制版主目录ID
                    ".catalog-list",
                    ".chapterList",
                    ".course_section"
                ]

                for selector in catalog_selectors:
                    try:
                        if page.locator(selector).is_visible(timeout=3000):
                            catalog_container = selector
                            logger.info(f"✅ 找到目录容器：{selector}")
                            break
                    except:
                        continue

                if not catalog_container:
                    retry_count += 1
                    logger.warning(f"⚠️ 第{retry_count}次未找到目录容器，刷新页面重试")
                    page.reload()
                    wait_page_stable(page)
                    continue

                # 定位目录里的章节项（优先找未完成的任务点）
                chapter_items = None
                chapter_selectors = [
                    f"{catalog_container} .posCatalog_name",  # 深职院章节名称
                    f"{catalog_container} .chapter_item",
                    f"{catalog_container} .catalog_item",
                    f"{catalog_container} .section_name"
                ]

                for selector in chapter_selectors:
                    try:
                        if page.locator(selector).count() > 0:
                            chapter_items = selector
                            logger.info(f"✅ 找到章节列表：{selector}，共{page.locator(selector).count()}个章节")
                            break
                    except:
                        continue

                if not chapter_items:
                    retry_count += 1
                    logger.warning(f"⚠️ 第{retry_count}次未找到章节列表，刷新页面重试")
                    page.reload()
                    wait_page_stable(page)
                    continue

                # 找到未完成的章节（优先点击带未完成标记的）
                unfinish_chapter = None
                unfinish_selectors = [
                    f"{catalog_container} .noundone",  # 深职院未完成标记
                    f"{catalog_container} .unfinish",
                    f"{catalog_container} .not-done",
                    f"{catalog_container} .orange"
                ]

                for selector in unfinish_selectors:
                    try:
                        if page.locator(selector).count() > 0:
                            unfinish_chapter = selector
                            logger.info(f"✅ 找到未完成章节：{page.locator(selector).count()}个")
                            # 点击第一个未完成章节
                            page.locator(selector).first.click()
                            wait_page_stable(page)
                            break
                    except:
                        continue

                # 如果没找到未完成标记，就从当前章节开始往下刷
                if not unfinish_chapter:
                    logger.info("ℹ️ 未找到未完成标记，从当前章节开始播放")

                # ====================== 4. 核心适配：深职院视频定位&播放 ======================
                logger.info("===== 开始定位视频元素 =====")
                video_retry = 0
                video_max_retry = 3

                while video_retry < video_max_retry:
                    # 深职院视频iframe层级穿透（2层嵌套，必须按这个顺序）
                    try:
                        # 第一层：课程内容主iframe
                        main_iframe = page.frame_locator("#iframe")
                        # 第二层：视频播放iframe（适配2种常见容器）
                        video_iframe = main_iframe.frame_locator("iframe").first
                        # 等待视频元素加载
                        video_element = video_iframe.locator("video")
                        video_element.wait_for(timeout=10000)
                        logger.info("✅ 成功定位到视频元素")
                        break
                    except Exception as e:
                        video_retry += 1
                        logger.warning(f"⚠️ 第{video_retry}次视频定位失败：{str(e)}")
                        page.reload()
                        wait_page_stable(page)
                        continue

                # 视频播放配置（静音+倍速+自动播放）
                page.evaluate("""() => {
                    // 适配深职院双层iframe的视频查找
                    const mainIframe = document.querySelector('#iframe');
                    if(!mainIframe) return;
                    const videoIframe = mainIframe.contentDocument.querySelector('iframe');
                    if(!videoIframe) return;
                    const video = videoIframe.contentDocument.querySelector('video');
                    if(video){
                        video.muted = true;
                        video.playbackRate = 2.0; // 可修改倍速，1.5更稳
                        video.volume = 0;
                        video.play();
                        console.log("视频启动成功，倍速2.0x");
                    }
                }""")
                logger.info("✅ 视频已启动 | 倍速：2.0x | 静音播放")

                # ====================== 5. 播放状态检测&自动下一集 ======================
                while True:
                    random_sleep(30, 45)
                    # 检测视频是否播放完成
                    is_finish = page.evaluate("""() => {
                        const mainIframe = document.querySelector('#iframe');
                        if(!mainIframe) return false;
                        const videoIframe = mainIframe.contentDocument.querySelector('iframe');
                        if(!videoIframe) return false;
                        // 检测2种完成状态：视频播放完毕 + 任务点完成标记
                        const video = videoIframe.contentDocument.querySelector('video');
                        const finishIcon = videoIframe.contentDocument.querySelector('.finish-icon, .ans-job-finished');
                        if(finishIcon || (video && video.ended)){
                            return true;
                        }
                        // 防止视频暂停，自动续播
                        if(video && video.paused && !video.ended){
                            video.play();
                        }
                        return false;
                    }""")

                    if is_finish:
                        logger.info("📌 当前章节播放完成，切换下一章")
                        # 点击下一章按钮（适配深职院2种按钮样式）
                        next_btn_selectors = [
                            "#nextBtn",
                            ".nextChapter",
                            ".next-btn",
                            "[title='下一节']"
                        ]
                        next_clicked = False
                        for selector in next_btn_selectors:
                            try:
                                if page.locator(selector).is_visible(timeout=3000):
                                    page.locator(selector).click()
                                    next_clicked = True
                                    wait_page_stable(page)
                                    break
                            except:
                                continue
                        
                        if not next_clicked:
                            logger.info("🎉 没有下一章了，所有课程刷完，脚本结束")
                            return
                        # 跳出循环，重新进入新章节的播放流程
                        break

                # 重置重试计数，进入下一轮章节循环
                retry_count = 0

        except Exception as e:
            logger.error(f"💥 全局运行异常：{str(e)}")
        finally:
            browser.close()
            logger.info("🔚 浏览器已关闭，本轮任务结束")

if __name__ == "__main__":
    run()
