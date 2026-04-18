# -*- coding: utf-8 -*-
"""
test_categories.py — 分类管理完整单元测试

覆盖：
- 分类 CRUD（创建/查询/更新/删除）
- 名称重复校验
- 数量上限校验
- 关联任务删除保护
- 用户隔离
- 注册时默认分类
"""

import time

import pytest


class TestGetCategories:
    """查询分类列表。"""

    def test_new_user_has_default_categories(self, client, auth_headers):
        """新用户注册后应有 4 个默认分类。"""
        resp = client.get("/api/categories", headers=auth_headers)
        assert resp.status_code == 200
        cats = resp.json()
        assert len(cats) >= 4
        names = [c["name"] for c in cats]
        assert "工作" in names
        assert "学习" in names
        assert "生活" in names
        assert "健康" in names

    def test_categories_have_color(self, client, auth_headers):
        """每个分类都应有颜色值。"""
        resp = client.get("/api/categories", headers=auth_headers)
        cats = resp.json()
        for c in cats:
            assert c["color"].startswith("#")
            assert len(c["color"]) == 7


class TestAddCategory:
    """创建分类。"""

    def test_add_category(self, client, auth_headers):
        resp = client.post("/api/categories", json={
            "name": f"测试分类_{int(time.time())}",
            "color": "#00b4d8",
        }, headers=auth_headers)
        assert resp.status_code == 200
        assert resp.json()["id"] > 0

    def test_add_category_default_color(self, client, auth_headers):
        """不传颜色时使用默认颜色。"""
        resp = client.post("/api/categories", json={
            "name": f"默认色_{int(time.time())}",
        }, headers=auth_headers)
        assert resp.status_code == 200

    def test_add_duplicate_name(self, client, auth_headers):
        """重复名称应返回 400。"""
        name = f"dup_{int(time.time())}"
        client.post("/api/categories", json={
            "name": name, "color": "#667eea",
        }, headers=auth_headers)
        resp = client.post("/api/categories", json={
            "name": name, "color": "#ff4b4b",
        }, headers=auth_headers)
        assert resp.status_code == 400
        assert "已存在" in resp.json()["detail"]

    def test_add_empty_name(self, client, auth_headers):
        """空名称应返回 422 (Pydantic 校验)。"""
        resp = client.post("/api/categories", json={
            "name": "", "color": "#667eea",
        }, headers=auth_headers)
        assert resp.status_code == 422

    def test_add_invalid_color(self, client, auth_headers):
        """无效颜色格式应返回 422。"""
        resp = client.post("/api/categories", json={
            "name": "无效色", "color": "red",
        }, headers=auth_headers)
        assert resp.status_code == 422

    def test_add_category_limit(self, client):
        """超过 20 个分类应返回 400。"""
        # 用独立用户测试上限
        import random
        username = f"lm{random.randint(1000,9999)}"
        reg_resp = client.post("/api/auth/register", json={
            "username": username,
            "password": "test123456",
            "password2": "test123456",
            "nickname": "",
            "email": "",
        })
        assert reg_resp.status_code == 200, f"注册失败: {reg_resp.text}"

        login_resp = client.post("/api/auth/login", json={
            "username": username,
            "password": "test123456",
        })
        assert login_resp.status_code == 200, f"登录失败: {login_resp.text}"
        headers = {"Authorization": f"Bearer {login_resp.json()['access_token']}"}

        # 新用户已有 4 个默认分类，再添加 16 个达到上限
        for i in range(16):
            resp = client.post("/api/categories", json={
                "name": f"cat_{i}", "color": "#667eea",
            }, headers=headers)
            assert resp.status_code == 200, f"第 {i+1} 个分类创建失败: {resp.text}"

        # 第 21 个应失败
        resp = client.post("/api/categories", json={
            "name": "over_limit", "color": "#667eea",
        }, headers=headers)
        assert resp.status_code == 400
        assert "上限" in resp.json()["detail"]


class TestUpdateCategory:
    """更新分类。"""

    def test_update_name(self, client, auth_headers):
        # 创建
        resp = client.post("/api/categories", json={
            "name": f"upd_{int(time.time())}", "color": "#667eea",
        }, headers=auth_headers)
        cat_id = resp.json()["id"]

        new_name = f"renamed_{int(time.time())}"
        resp = client.put(f"/api/categories/{cat_id}", json={
            "name": new_name,
        }, headers=auth_headers)
        assert resp.status_code == 200

        # 验证
        cats = client.get("/api/categories", headers=auth_headers).json()
        updated = [c for c in cats if c["id"] == cat_id]
        assert len(updated) == 1
        assert updated[0]["name"] == new_name

    def test_update_color(self, client, auth_headers):
        resp = client.post("/api/categories", json={
            "name": f"color_{int(time.time())}", "color": "#667eea",
        }, headers=auth_headers)
        cat_id = resp.json()["id"]

        resp = client.put(f"/api/categories/{cat_id}", json={
            "color": "#e91e63",
        }, headers=auth_headers)
        assert resp.status_code == 200

    def test_update_nonexistent(self, client, auth_headers):
        """更新不存在的分类应返回 404。"""
        resp = client.put("/api/categories/99999", json={
            "name": "不存在",
        }, headers=auth_headers)
        assert resp.status_code == 404

    def test_update_name_conflict(self, client, auth_headers):
        """更新为已存在的名称应返回 400。"""
        name1 = f"c1_{int(time.time())}"
        name2 = f"c2_{int(time.time())}"
        client.post("/api/categories", json={
            "name": name1, "color": "#667eea",
        }, headers=auth_headers)
        resp2 = client.post("/api/categories", json={
            "name": name2, "color": "#ff4b4b",
        }, headers=auth_headers)
        cat2_id = resp2.json()["id"]

        resp = client.put(f"/api/categories/{cat2_id}", json={
            "name": name1,
        }, headers=auth_headers)
        assert resp.status_code == 400


class TestDeleteCategory:
    """删除分类。"""

    def test_delete_empty_category(self, client, auth_headers):
        """无关联任务的分类可以删除。"""
        resp = client.post("/api/categories", json={
            "name": f"del_{int(time.time())}", "color": "#667eea",
        }, headers=auth_headers)
        cat_id = resp.json()["id"]

        resp = client.delete(f"/api/categories/{cat_id}", headers=auth_headers)
        assert resp.status_code == 200

    def test_delete_nonexistent(self, client, auth_headers):
        """删除不存在的分类应返回 404。"""
        resp = client.delete("/api/categories/99999", headers=auth_headers)
        assert resp.status_code == 404

    def test_delete_with_tasks_blocked(self, client, auth_headers):
        """有关联任务的分类应拒绝删除。"""
        # 找到「工作」分类
        cats = client.get("/api/categories", headers=auth_headers).json()
        work_cat = [c for c in cats if c["name"] == "工作"]
        if not work_cat:
            pytest.skip("无工作分类")
        cat_id = work_cat[0]["id"]

        # 添加一个任务到「工作」分类
        client.post("/api/tasks", json={
            "title": "测试关联任务",
            "category": "工作",
            "quadrant": 1,
        }, headers=auth_headers)

        # 尝试删除应失败
        resp = client.delete(f"/api/categories/{cat_id}", headers=auth_headers)
        assert resp.status_code == 400
        assert "任务" in resp.json()["detail"]


class TestCategoryIsolation:
    """用户隔离测试。"""

    def test_cross_user_invisible(self, client):
        """A 用户的分类不应被 B 用户看到。"""
        # 用户 A
        ts = int(time.time())
        client.post("/api/auth/register", json={
            "username": f"cat_a_{ts}", "password": "test123456",
            "password2": "test123456", "nickname": "", "email": "",
        })
        login_a = client.post("/api/auth/login", json={
            "username": f"cat_a_{ts}", "password": "test123456",
        })
        headers_a = {"Authorization": f"Bearer {login_a.json()['access_token']}"}

        # 用户 B
        client.post("/api/auth/register", json={
            "username": f"cat_b_{ts}", "password": "test123456",
            "password2": "test123456", "nickname": "", "email": "",
        })
        login_b = client.post("/api/auth/login", json={
            "username": f"cat_b_{ts}", "password": "test123456",
        })
        headers_b = {"Authorization": f"Bearer {login_b.json()['access_token']}"}

        # A 创建私有分类
        client.post("/api/categories", json={
            "name": "A的私有分类", "color": "#e91e63",
        }, headers=headers_a)

        # B 查询不应看到
        cats_b = client.get("/api/categories", headers=headers_b).json()
        names_b = [c["name"] for c in cats_b]
        assert "A的私有分类" not in names_b

    def test_cross_user_delete_blocked(self, client):
        """A 用户不能删除 B 用户的分类。"""
        ts = int(time.time())
        # 用户 A
        client.post("/api/auth/register", json={
            "username": f"iso_a_{ts}", "password": "test123456",
            "password2": "test123456", "nickname": "", "email": "",
        })
        login_a = client.post("/api/auth/login", json={
            "username": f"iso_a_{ts}", "password": "test123456",
        })
        headers_a = {"Authorization": f"Bearer {login_a.json()['access_token']}"}

        # A 创建分类
        resp = client.post("/api/categories", json={
            "name": "A的分类", "color": "#667eea",
        }, headers=headers_a)
        cat_id = resp.json()["id"]

        # 用户 B
        client.post("/api/auth/register", json={
            "username": f"iso_b_{ts}", "password": "test123456",
            "password2": "test123456", "nickname": "", "email": "",
        })
        login_b = client.post("/api/auth/login", json={
            "username": f"iso_b_{ts}", "password": "test123456",
        })
        headers_b = {"Authorization": f"Bearer {login_b.json()['access_token']}"}

        # B 尝试删除 A 的分类
        resp = client.delete(f"/api/categories/{cat_id}", headers=headers_b)
        assert resp.status_code == 404
