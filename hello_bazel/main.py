from hello_bazel import CommonConfiguration
from hello_bazel.app import make_message


def main() -> None:
    print(make_message(CommonConfiguration(who_am_i="Bazel")))


if __name__ == "__main__":
    main()
