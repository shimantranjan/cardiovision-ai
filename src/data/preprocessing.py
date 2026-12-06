"""Shared RGB preprocessing for training and checkpoint-backed inference."""

from torchvision import transforms


def build_transform(image_size, mean, std, *, augment=False):
    operations = [transforms.Resize((image_size, image_size), antialias=True)]
    if augment:
        operations.extend([
            transforms.RandomHorizontalFlip(),
            transforms.RandomRotation(10),
            transforms.ColorJitter(brightness=0.1, contrast=0.1, saturation=0.1),
        ])
    operations.extend([transforms.ToTensor(), transforms.Normalize(mean, std)])
    return transforms.Compose(operations)
