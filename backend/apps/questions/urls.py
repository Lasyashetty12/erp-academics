from django.urls import path

from . import bank_views, image_views, stored_views, views

app_name = "questions"

urlpatterns = [
    path("", views.QuestionListCreateView.as_view(), name="list"),
    path("<int:pk>/", views.QuestionDetailView.as_view(), name="detail"),
    path("<int:pk>/images/", image_views.QuestionImagesView.as_view(), name="question-images"),
    path("bank/syllabus/", bank_views.BankSyllabusView.as_view(), name="bank-syllabus"),
    path("bank/questions/", bank_views.BankChapterQuestionsView.as_view(), name="bank-questions"),
    path("papers/", stored_views.PaperListCreateView.as_view(), name="papers"),
    path("papers/<int:pk>/", stored_views.PaperDetailView.as_view(), name="paper"),
    path("tests/", stored_views.TestListCreateView.as_view(), name="tests"),
    path("tests/<int:pk>/", stored_views.TestDetailView.as_view(), name="test"),
]
