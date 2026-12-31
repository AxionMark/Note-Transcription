"""浏览器和 Windows 桌面版共用的帧记标志。"""

APP_ICON = """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 128 128">
  <defs>
    <linearGradient id="blue" x1=".5" y1="0" x2=".5" y2="1">
      <stop stop-color="#2688fb"/><stop offset=".55" stop-color="#175ad9"/><stop offset="1" stop-color="#123698"/>
    </linearGradient>
    <linearGradient id="cyan" x1=".5" y1="0" x2=".5" y2="1">
      <stop stop-color="#70eafb"/><stop offset="1" stop-color="#4ba5fe"/>
    </linearGradient>
    <clipPath id="tile"><rect x="3" y="3" width="122" height="122" rx="30"/></clipPath>
    <linearGradient id="paper" x1=".5" y1="0" x2=".5" y2="1">
      <stop stop-color="#fff"/><stop offset="1" stop-color="#eaf5ff"/>
    </linearGradient>
  </defs>
  <rect x="3" y="3" width="122" height="122" rx="30" fill="url(#blue)"/>
  <path clip-path="url(#tile)" fill="#092375" opacity=".3" d="M27 101L59 80H81V31H94L125 62V125H51Z"/>
  <path fill="url(#cyan)" d="M82 75V31H90Q104 31 104 45V100Q104 108 97 104L59 84Z"/>
  <path fill="url(#paper)" fill-rule="evenodd" d="M25 36Q25 23 38 23H80Q93 23 93 36V91Q93 96 88 94L61 84Q59 83 57 84L32 101Q25 105 25 97Z M53 41Q47 38 47 45V68Q47 75 53 72L74 60Q80 56.5 74 53Z"/>
</svg>"""
