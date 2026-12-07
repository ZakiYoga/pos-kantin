from rest_framework.routers import SimpleRouter

from .views import EmployeeViewSet, PositionViewSet, ShiftViewSet

router = SimpleRouter()
router.register("employees", EmployeeViewSet, basename="employee")
router.register("positions", PositionViewSet, basename="position")
router.register("shifts", ShiftViewSet, basename="shift")

urlpatterns = router.urls
