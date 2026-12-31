.class public Ldemo/Label;
.super Ljava/lang/Object;

.method public static filename()Ljava/lang/String;
    .locals 2
    const-string v1, "assets/note.txt" # path only
    new-instance v0, Ljava/io/File;
    invoke-direct {v0, v1}, Ljava/io/File;-><init>(Ljava/lang/String;)V
    invoke-virtual {v0}, Ljava/io/File;->getName()Ljava/lang/String;
    move-result-object v1
    return-object v1
.end method
