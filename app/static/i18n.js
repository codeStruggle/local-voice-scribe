// Texts of the page. To add a language, copy one block, translate it and add it to LANGS.
const LANGS = {
  zh: {
    _name: '中文', _html: 'zh-CN', _locale: 'zh-CN',
    title: '录音转文字', back: '‹ 返回', pick: '选择录音或视频', formats: 'm4a、mp3、wav、mp4、amr、silk 等，可多选', record: '开始录音',
    speakers: '说话人', auto_spk: '自动区分', no_spk: '不区分', n_people: '{0} 个人', spoken: '录音语言', zh: '中文', auto: '自动', yue: '粤语', en: '英语', ja: '日语', ko: '韩语',
    merge: '多个文件合成一份记录（适合微信语音，按文件名排序）', copy: '复制全文', copied: '已复制', copy_failed: '复制失败', srt: '字幕 SRT', del: '删除', sure: '确定删除？', retry: '重试', use_part: '转写已录部分',
    wait_upload: '请等当前上传完成', empty_file: '文件是空的', uploading: '正在上传 {0}%，请不要关闭页面', uploaded: '上传完成，正在转写。现在可以关闭页面。', many_files: '{0} 等 {1} 个文件',
    need_https: '浏览器只允许在 HTTPS 地址上录音。请用 https:// 打开，或先用手机自带的录音机录好再上传。', no_mic: '没有麦克风权限，请在浏览器里允许后再试',
    rec_title: '录音 {0}', stop: '停止并转写  {0}', rec_on: '正在录音。请保持屏幕亮着，不要切换到别的 App。', rec_late: '网络断开，录音仍在继续，恢复后会自动补传。请不要关闭页面。', rec_saving: '正在保存录音，请不要关闭页面', rec_saved: '录音已保存，正在转写。现在可以关闭页面。',
    s_decode: '读取音频', s_encode: '准备音频', s_speakers: '区分说话人', s_vad: '查找语音', s_listen: '定位语音', s_asr: '识别文字', left: '约剩 {0} 分钟',
    how_many: '重新划分说话人', assign: '改成别人说的', lose_edits: '重新划分会丢掉你对文字和名字的修改，继续吗？',
    quality: '模式', accurate: '高准确（较慢）', fast: '快速（错字较多）',
    length: '时长 {0}', queued: '排队中', st_uploading: '上传中', st_upload_bad: '上传未完成', st_recording: '录音中', st_rec_bad: '录音没有正常结束', nothing: '没有听到说话声',
    offline: '连不上服务器：{0}', skipped: '这些文件没有可用的声音，已跳过：{0}', not_saved: '没有保存：{0}', rename: '改名', speaker_n: '说话人 {0}', speaker_name: '说话人名字',
    e_not_found: '找不到这条记录', e_killed: '转写进程被中断，可能是内存不足', e_bad_request: '请求无效', e_closed: '这条记录不能再上传', e_gap: '上传的数据不完整，请重试', e_too_big: '文件太大，上限 {0} GB', e_busy: '已经在处理了', e_incomplete: '文件还没上传完',
    e_no_audio: '这个文件里没有可用的声音，或格式不支持', e_failed: '转写出错：{0}', e_http: '服务器没有正常回应（{0}）', e_proxy: '文件太大，被服务器或反向代理拒绝', e_network: '上传中断，请检查网络后再试',
  },
  en: {
    _name: 'English', _html: 'en', _locale: undefined,
    title: 'Local Voice Scribe', back: '‹ Back', pick: 'Choose recordings or videos', formats: 'm4a, mp3, wav, mp4, amr, silk and more; several at once', record: 'Start recording',
    speakers: 'Speakers', auto_spk: 'Detect', no_spk: 'Don’t separate', n_people: '{0} people', spoken: 'Spoken language', zh: 'Chinese', auto: 'Detect', yue: 'Cantonese', en: 'English', ja: 'Japanese', ko: 'Korean',
    merge: 'Join several files into one transcript (for voice messages, sorted by file name)', copy: 'Copy all', copied: 'Copied', copy_failed: 'Copy failed', srt: 'SRT', del: 'Delete', sure: 'Really delete?', retry: 'Try again', use_part: 'Transcribe what was recorded',
    wait_upload: 'Please wait for the current upload', empty_file: 'The file is empty', uploading: 'Uploading, {0}%. Keep this page open.', uploaded: 'Upload finished, transcribing now. You can close this page.', many_files: '{0} and {2} more',
    need_https: 'Browsers allow recording only on HTTPS pages. Open this page with https://, or record with your phone’s recorder app and upload the file.', no_mic: 'No access to the microphone. Allow it in the browser and try again.',
    rec_title: 'Recording {0}', stop: 'Stop and transcribe  {0}', rec_on: 'Recording. Keep the screen on and stay in this app.', rec_late: 'Connection lost. Recording continues and will be sent once you are back online. Keep this page open.', rec_saving: 'Saving the recording. Keep this page open.', rec_saved: 'Recording saved, transcribing now. You can close this page.',
    s_decode: 'Reading audio', s_encode: 'Preparing audio', s_speakers: 'Separating speakers', s_vad: 'Finding speech', s_listen: 'Locating speech', s_asr: 'Transcribing', left: 'about {0} min left',
    how_many: 'Separate speakers again', assign: 'Give this sentence to someone else', lose_edits: 'This discards your changes to the text and the names. Continue?',
    quality: 'Mode', accurate: 'Accurate (slower)', fast: 'Fast (more mistakes)',
    length: '{0}', queued: 'Waiting', st_uploading: 'Uploading', st_upload_bad: 'Upload not finished', st_recording: 'Recording', st_rec_bad: 'Recording ended unexpectedly', nothing: 'No speech found',
    offline: 'Can’t reach the server: {0}', skipped: 'Skipped, because they contain no usable audio: {0}', not_saved: 'Not saved: {0}', rename: 'Rename', speaker_n: 'Speaker {0}', speaker_name: 'Speaker name',
    e_not_found: 'This transcript no longer exists', e_killed: 'Transcription was stopped, possibly because memory ran out', e_bad_request: 'Invalid request', e_closed: 'Nothing more can be uploaded to this transcript', e_gap: 'The upload is incomplete, please try again', e_too_big: 'The file is too large. The limit is {0} GB.', e_busy: 'Already being processed', e_incomplete: 'The upload is not finished',
    e_no_audio: 'This file contains no usable audio, or its format is not supported', e_failed: 'Transcription failed: {0}', e_http: 'Unexpected answer from the server ({0})', e_proxy: 'The file is too large for the server or its reverse proxy', e_network: 'Upload interrupted. Check your connection and try again.',
  },
};
let UI; try { UI = localStorage.ui; } catch {}
if (!LANGS[UI]) UI = (navigator.languages || [navigator.language]).some(l => /^zh/i.test(l || '')) ? 'zh' : 'en';
const T = (k, ...a) => (LANGS[UI][k] ?? k).replace(/\{(\d)\}/g, (_, i) => a[i] ?? '');
/** Text for an error code from the server, such as "too_big:2". Unknown texts are shown unchanged. */
const errText = d => { d = String(d ?? ''); const [, c, x] = d.match(/^([a-z_]+)(?::([\s\S]*))?$/) || []; return c && LANGS[UI]['e_' + c] ? T('e_' + c, x || '') : d; };
