"""密码哈希的实现。

领域层只定义了“算哈希”和“比对”两件事（domain.repositories.PasswordHasher），
用哪种算法是这里的实现细节。这里用 Werkzeug 自带的函数，它随 Flask 一起安装，
不需要额外的依赖。

数据库的 sys_user.password 列存的就是这里算出来的串，形如

    scrypt:32768:8:1$<盐>$<哈希>

约 160 个字符。串里带着算法名、参数和盐，比对时不需要别的信息。
每次算出来的结果都不同（盐是随机的），所以不能靠“再算一遍看是否相等”来比对，
必须用 verify。
"""

from __future__ import annotations

from werkzeug.security import check_password_hash, generate_password_hash


class WerkzeugPasswordHasher:
    def hash(self, password: str) -> str:
        """算出密码的哈希串。密码强度的检查不在这里，见 domain.user.check_password_strength。"""
        return generate_password_hash(password)

    def verify(self, password: str, password_hash: str) -> bool:
        """密码和哈希串是否匹配。

        哈希串为空、不是哈希格式、算法不认识时都返回 False，而不是报错：
        登录校验不该因为库里一条坏数据而崩溃，只是这个账号登不上。
        """
        if not password or not password_hash:
            return False
        try:
            return check_password_hash(password_hash, password)
        except (ValueError, TypeError):
            return False
