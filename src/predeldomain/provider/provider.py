import os
import re
from datetime import datetime

from predeldomain.utils.enum import Mode

"""
Provider 提供者：负责预删除域名列表的下载、筛选与分类。
可用性查询交给查询调度器（见 predeldomain.query）。
"""


class Provider:
    data = []
    proxy_url = ''

    def __init__(
        self,
        length=3,
        mode=Mode.ALPHABETIC.value,  # noqa: F821
        output=False,
    ):
        self.length = length
        self.mode = mode
        self.output = output

        self.proxy_url = os.environ.get('PROXY', '')

    def entry(self):  # noqa: B027
        """
        主函数
        """
        pass

    def data_all(self):
        """
        获取所有数据
        """
        return self.data

    def data_early(self):
        """
        获取昨日数据
        """
        return self.data[0] if len(self.data) > 0 else []

    def data_today(self):
        """
        获取今日数据
        """
        return self.data[1] if len(self.data) > 1 else []

    def data_tomorrow(self):
        """
        获取明日数据
        """
        return self.data[2] if len(self.data) > 2 else []

    def data_future(self):
        """
        获取未来数据
        """
        return self.data[3:] if len(self.data) > 3 else []

    def match_mode(self, data):
        """
        匹配模式
        """
        if self.mode == Mode.ALPHANUMERIC.value and not re.match(
            r'^[a-zA-Z0-9]+$', data
        ):
            return False
        if self.mode == Mode.NUMERIC.value and not re.match(r'^[0-9]+$', data):
            return False
        if self.mode == Mode.ALPHABETIC.value and not re.match(r'^[a-zA-Z]+$', data):
            return False
        return True

    def remove_file(self, file_name: str):
        """
        删除文件
        """
        if os.path.isfile(file_name):
            os.remove(file_name)

    def should_download_file(self, file_name: str):
        """
        检查是否需要下载文件
        """
        if not os.path.isfile(file_name):
            return True
        file_time = datetime.fromtimestamp(os.path.getmtime(file_name))
        return file_time.date() != datetime.now().date()
