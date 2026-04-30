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

# 环境变量读取（和之前完全兼容，不用改Secrets）
USERNAME = os.getenv("LEARNING_USERNAME")
PASSWORD = os.getenv("LEARNING_PASSWORD")
COURSE_URL = os.getenv("COURSE_URL")

# ========== 核心配置（可按需修改）==========
PLAYBACK_RATE = 1.5  # 播放倍速，建议1.5倍更稳，防检测
MAX_RETRY = 3  # 单章节最大重试次数
RANDOM_SLEEP_MIN = 1  # 操作最小间隔（秒）
RANDOM_SLEEP_MAX = 3  # 操作最大间隔（秒）
# ==========================================

# 随机延时（模拟人工）
def random_sleep(min_s: float = RANDOM_SLEEP_MIN, max_s: float = RANDOM_SLEEP_MAX):
    time.sleep(random.uniform(min_s, max_s))

# 页面稳定等待
def wait_page_stable(page, timeout: int = 8000):
    try:
        page.wait_for_load_state("networkidle", timeout=timeout)
    except:
        pass
    random_sleep()

# 全场景弹窗自动处理
def auto_handle_popup(page):
    popup_handles = [
        {"selector": "text=去学习", "action": "click", "desc": "未完成任务点-去学习"},
        {"selector": "text=继续学习", "action": "click", "desc": "继续学习弹窗"},
        {"selector": "text=知道了", "action": "click", "desc": "提示弹窗-知道了"},
        {"selector": "text=不保存", "action": "click", "desc": "笔记未保存-不保存"},
        {"selector": "text=取消", "action": "click", "desc": "打开APP提示-取消"},
        {"selector": "text=看不清", "action": "click", "desc": "验证码-刷新"},
    ]
    # 特殊熔断：当日任务点/时长上限
    if page.locator("text=今日视频任务点完成数已达上限").is_visible(timeout=1000):
        logger.error("❌ 触发当日任务点上限，脚本自动停止，避免封号")
        return "stop"
    if page.locator("text=今日视频观看时长已达上限").is_visible(timeout=1000):
        logger.error("❌ 触发当日时长上限，脚本自动停止，避免封号")
        return "stop"
    
    # 循环处理所有弹窗
    for handle in popup_handles:
        try:
            if page.locator(handle["selector"]).is_visible(timeout=1000):
                page.locator(handle["selector"]).click()
                logger.info(f"✅ 自动处理弹窗：{handle['desc']}")
                random_sleep()
        except:
            continue
    return "continue"

# 视频播放与任务点完成检测
def play_video_until_finish(page):
    try:
        # 穿透多层iframe（适配深职院学习通结构）
        outer_iframe = page.frame_locator("iframe[class*='ans-iframe']").first
        video_iframe = outer_iframe.frame_locator("iframe").first
        
        # 检测是否有视频
        video_element = video_iframe.locator("video")
        if video_element.count() == 0:
            logger.info("📌 当前章节无视频任务点，直接跳过")
            return True
        
        # 视频播放配置
        page.evaluate(f"""() => {{
            const iframe = document.querySelector('iframe.ans-iframe');
            if(!iframe) return;
            const innerIframe = iframe.contentDocument.querySelector('iframe');
            if(!innerIframe) return;
            const video = innerIframe.contentDocument.querySelector('video');
            if (video) {{
                video.muted = true;
                video.playbackRate = {PLAYBACK_RATE};
                video.volume = 0;
                video.play();
                console.log("视频启动成功，倍速{PLAYBACK_RATE}x");
            }}
        }}""")
        logger.info(f"▶️  视频开始播放 | 倍速：{PLAYBACK_RATE}x")

        # 循环检测任务点是否完成
        while True:
            # 处理中途弹窗
            popup_status = auto_handle_popup(page)
            if popup_status == "stop":
                return False
            # 检测完成图标
            finish_icon = video_iframe.locator(".finish-icon, .video-finish, .task-point-finish")
            if finish_icon.is_visible(timeout=2000):
                logger.info("✅ 当前章节视频任务点已完成")
                return True
            # 检测播放状态，防止暂停
            page.evaluate("""() => {
                const iframe = document.querySelector('iframe.ans-iframe');
                if(!iframe) return;
                const innerIframe = iframe.contentDocument.querySelector('iframe');
                if(!innerIframe) return;
                const video = innerIframe.contentDocument.querySelector('video');
                if (video && video.paused) {
                    video.play();
                }
            }""")
            random_sleep(30, 45)  # 每30-45秒检测一次，降低请求频率

    except Exception as e:
        logger.warning(f"⚠️  视频播放异常：{str(e)}")
        return False

def run():
    with sync_playwright() as p:
        # 浏览器启动配置（防检测核心）
        browser = p.chromium.launch(
            headless=True,
            args=[
                "--no-sandbox",
                "--disable-dev-shm-usage",
                "--disable-blink-features=AutomationControlled",
                "--disable-gpu",
                "--window-size=1280,720"
            ]
        )
        # 浏览器上下文伪装
        context = browser.new_context(
            user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130.0.0.0 Safari/537.36",
            viewport={"width": 1280, "height": 720},
            locale="zh-CN",
            ignore_https_errors=True
        )
        # 隐藏自动化特征
        context.add_init_script("""
            Object.defineProperty(navigator, 'webdriver', {get: () => undefined});
            Object.defineProperty(navigator, 'plugins', {get: () => [1,2,3,4,5]});
            Object.defineProperty(navigator, 'languages', {get: () => ['zh-CN', 'zh']});
            window.chrome = {runtime: {}};
        """)
        page = context.new_page()
        page.set_default_timeout(30000)
        finish_count = 0
        fail_chapters = []

        try:
            # ---------------------- 1. 登录环节 ----------------------
            logger.info("===== 开始登录学习通 =====")
            page.goto("https://passport2.chaoxing.com/login")
            wait_page_stable(page)
            
            # 账号密码输入
            page.fill("#phone", USERNAME)
            random_sleep()
            page.fill("#pwd", PASSWORD)
            random_sleep()
            page.click("#loginBtn")
            wait_page_stable(page, timeout=10000)
            logger.info("✅ 登录成功")

            # ---------------------- 2. 进入课程&加载目录 ----------------------
            logger.info("===== 进入目标课程，加载章节目录 =====")
            page.goto(COURSE_URL)
            wait_page_stable(page, timeout=15000)
            
            # 处理初始弹窗
            popup_status = auto_handle_popup(page)
            if popup_status == "stop":
                return

            # 展开所有目录节点（获取全量章节）
            logger.info("📂 正在展开所有章节目录")
            expand_btns = page.locator(".chapter_item .expand_icon, .catalog_switch").all()
            for btn in expand_btns:
                try:
                    if btn.is_visible():
                        btn.click()
                        random_sleep(0.5, 1)
                except:
                    continue
            wait_page_stable(page)

            # 获取所有章节列表（过滤出有效子章节，跳过父级标题）
            chapter_items = page.locator(".catalog_list .chapter_item[title], .chapter_item a[href*='chapterId']").all()
            logger.info(f"📋 共获取到 {len(chapter_items)} 个章节，开始遍历刷课")

            # ---------------------- 3. 核心遍历刷课循环 ----------------------
            for index, chapter in enumerate(chapter_items):
                chapter_name = chapter.get_attribute("title", timeout=2000) or f"第{index+1}章节"
                logger.info(f"\n===== 正在处理【{chapter_name}】({index+1}/{len(chapter_items)}) =====")
                
                # 章节重试机制
                retry_times = 0
                chapter_success = False
                while retry_times < MAX_RETRY:
                    try:
                        # 点击进入章节
                        chapter.click()
                        wait_page_stable(page)
                        
                        # 处理弹窗
                        popup_status = auto_handle_popup(page)
                        if popup_status == "stop":
                            raise Exception("触发当日上限，停止脚本")
                        
                        # 播放视频直到完成
                        play_result = play_video_until_finish(page)
                        if play_result:
                            chapter_success = True
                            finish_count += 1
                            break
                        else:
                            retry_times += 1
                            logger.warning(f"⚠️  章节重试 {retry_times}/{MAX_RETRY}")
                            page.reload()
                            wait_page_stable(page)
                    except Exception as e:
                        retry_times += 1
                        logger.error(f"❌ 章节处理异常：{str(e)}，重试 {retry_times}/{MAX_RETRY}")
                        random_sleep(5, 10)
                
                if not chapter_success:
                    fail_chapters.append(chapter_name)
                    logger.error(f"❌ 章节【{chapter_name}】处理失败，已跳过")

            # ---------------------- 4. 最终完成报告 ----------------------
            logger.info("\n" + "="*50)
            logger.info(f"🎉 刷课任务执行完成！")
            logger.info(f"✅ 成功完成视频任务点章节数：{finish_count}")
            logger.info(f"❌ 失败章节数：{len(fail_chapters)}")
            if fail_chapters:
                logger.info(f"失败章节列表：{fail_chapters}")
            logger.info("="*50)

        except Exception as e:
            logger.error(f"💥 全局运行异常：{str(e)}")
        finally:
            browser.close()
            logger.info("🔚 浏览器已关闭，脚本运行结束")

if __name__ == "__main__":
    run()
