// ignore: unused_import
import 'package:intl/intl.dart' as intl;

import 'app_localizations.dart';

// ignore_for_file: type=lint

/// The translations for English (`en`).
class AppLocalizationsEn extends AppLocalizations {
  AppLocalizationsEn([String locale = 'en']) : super(locale);

  @override
  String get appName => 'VeloraUG';

  @override
  String get home => 'Home';

  @override
  String get search => 'Search';

  @override
  String get account => 'Account';

  @override
  String get admin => 'Admin';

  @override
  String get loading => 'Loading…';

  @override
  String get loadingMore => 'Loading more…';

  @override
  String get tryAgain => 'Try again';

  @override
  String get back => 'Back';

  @override
  String get cancel => 'Cancel';

  @override
  String get save => 'Save';

  @override
  String get saved => 'Saved.';

  @override
  String get saving => 'Saving…';

  @override
  String get done => 'Done';

  @override
  String get copy => 'Copy';

  @override
  String get copied => 'Copied.';

  @override
  String get refresh => 'Refresh';

  @override
  String get remove => 'Remove';

  @override
  String get required => 'Required.';

  @override
  String get showMore => 'Show more';

  @override
  String get seeAll => 'See all';

  @override
  String seeAllOf(String row) {
    return 'See all of $row';
  }

  @override
  String get busy => 'VeloraUG is busy right now. Try again in a moment.';

  @override
  String get unreachable =>
      'Couldn\'t reach VeloraUG. Check your connection and try again.';

  @override
  String get somethingWentWrong => 'Something went wrong. Try again.';

  @override
  String get notAvailable => 'This isn\'t available.';

  @override
  String get noApiAddress => 'This version of the app can\'t reach VeloraUG.';

  @override
  String get signInNotAccepted =>
      'VeloraUG didn\'t accept your sign-in. Sign out, then sign in again.';

  @override
  String numberBetween(int min, int max) {
    return 'Use a whole number from $min to $max.';
  }

  @override
  String tooLong(int max) {
    return 'Use $max characters or fewer.';
  }

  @override
  String get password => 'Password';

  @override
  String get showPassword => 'Show password';

  @override
  String get hidePassword => 'Hide password';

  @override
  String get searchLabel => 'Search titles and VJs';

  @override
  String get clearSearch => 'Clear search';

  @override
  String get homeHeading => 'Welcome to VeloraUG';

  @override
  String get homeIntro =>
      'Movies and series translated into Luganda by Uganda\'s VJs.';

  @override
  String get catalogueNotSetUpTitle => 'The catalogue isn\'t set up';

  @override
  String get catalogueNotSetUpMessage =>
      'This version of the app has no address for VeloraUG\'s service, so it has nothing to show.';

  @override
  String get homeLoadFailed => 'Couldn\'t load the catalogue';

  @override
  String get listLoadFailed => 'Couldn\'t load this list';

  @override
  String get nothingYetTitle => 'Nothing to watch yet';

  @override
  String get nothingHereTitle => 'Nothing here yet';

  @override
  String get nothingYetMessage =>
      'New movies and series will appear here as soon as they are added.';

  @override
  String get latest => 'Latest';

  @override
  String get movies => 'Movies';

  @override
  String get series => 'Series';

  @override
  String get movie => 'Movie';

  @override
  String get seriesBadge => 'Series';

  @override
  String inLanguage(String language) {
    return 'In $language';
  }

  @override
  String get loadingTitles => 'Loading titles';

  @override
  String get loadingVj => 'Loading the VJ';

  @override
  String get vjNotFoundTitle => 'This VJ isn\'t available';

  @override
  String get vjNotFoundMessage =>
      'They may have nothing published yet. Go back to find something else to watch.';

  @override
  String get vjLoadFailed => 'Couldn\'t load this VJ';

  @override
  String get vjNoBio => 'No biography yet.';

  @override
  String get loadingEdition => 'Loading the title';

  @override
  String get editionNotFoundTitle => 'This title isn\'t available';

  @override
  String get editionNotFoundMessage =>
      'It may have been removed from VeloraUG. Go back to find something else to watch.';

  @override
  String get editionLoadFailed => 'Couldn\'t load this title';

  @override
  String editionLabelLink(String label) {
    return '$label. Opens the VJ\'s page.';
  }

  @override
  String alsoKnownAs(String title) {
    return 'Original title: $title';
  }

  @override
  String runtimeMinutes(int minutes) {
    return '$minutes min';
  }

  @override
  String runtimeHours(int hours) {
    return '$hours h';
  }

  @override
  String runtimeHoursMinutes(int hours, int minutes) {
    return '$hours h $minutes min';
  }

  @override
  String get trailer => 'Trailer';

  @override
  String get watch => 'Watch';

  @override
  String get signInToWatchButton => 'Sign in to watch';

  @override
  String get signInFirst => 'Sign in first';

  @override
  String get notAvailableHere => 'Not available here';

  @override
  String get comingSoon => 'Coming soon';

  @override
  String get episodes => 'Episodes';

  @override
  String get noEpisodesTitle => 'No episodes yet';

  @override
  String get noEpisodesMessage =>
      'Episodes will appear here as soon as they are added.';

  @override
  String seasonNumber(int season) {
    return 'Season $season';
  }

  @override
  String episodeNumber(int episode) {
    return 'Episode $episode';
  }

  @override
  String playEpisode(int season, int episode) {
    return 'Play season $season, episode $episode';
  }

  @override
  String get gettingReady => 'Getting the video ready';

  @override
  String get couldNotPlay => 'Couldn\'t play this';

  @override
  String get playbackStopped =>
      'Playback stopped. Check your connection, then try again from where you were.';

  @override
  String episodeHeading(String title, int season, int episode) {
    return '$title · S$season E$episode';
  }

  @override
  String get nextEpisode => 'Next episode';

  @override
  String nextEpisodeOf(int season, int episode) {
    return 'Next episode: season $season, episode $episode';
  }

  @override
  String upNext(int season, int episode) {
    return 'Up next: S$season E$episode';
  }

  @override
  String get loadingVideo => 'Loading the video';

  @override
  String get pause => 'Pause';

  @override
  String get play => 'Play';

  @override
  String get position => 'Position';

  @override
  String get signInToWatch => 'Sign in to watch.';

  @override
  String get notReadyToWatch => 'This can\'t be watched yet.';

  @override
  String get adminOnly => 'This account isn\'t an admin.';

  @override
  String get searchHeading => 'Search';

  @override
  String get searchIdleTitle => 'Find a movie, series or VJ';

  @override
  String searchIdleMessage(int count) {
    return 'Type at least $count letters of a title or a VJ\'s name.';
  }

  @override
  String get searchFailed => 'Couldn\'t search';

  @override
  String get searchNoneTitle => 'Nothing matches';

  @override
  String searchNoneMessage(String query) {
    return 'No title or VJ in VeloraUG matches \"$query\".';
  }

  @override
  String searchResultCount(int count, String query) {
    String _temp0 = intl.Intl.pluralLogic(
      count,
      locale: localeName,
      other: '$count results for \"$query\"',
      one: '1 result for \"$query\"',
    );
    return '$_temp0';
  }

  @override
  String searchResultsFor(String query) {
    return 'Results for \"$query\"';
  }

  @override
  String get searchDescribeLabel => 'Search movies, series and VJs';

  @override
  String get searchDescribeHint =>
      'Search movies, series, VJs or describe what you want to watch…';

  @override
  String get searchDescribeIdleTitle => 'Find something to watch';

  @override
  String get searchDescribeIdleMessage =>
      'Type a title, a VJ\'s name, or a few words about what you\'d like to watch.';

  @override
  String get searchExamplesLabel => 'Try';

  @override
  String get searchExampleFunny => 'a funny family movie';

  @override
  String get searchExampleAction => 'action with car chases';

  @override
  String get searchExampleLove => 'a love story';

  @override
  String searchDescribeNoneMessage(String query) {
    return 'Nothing in VeloraUG matches \"$query\". Try a title, a VJ\'s name, or other words for the story.';
  }

  @override
  String get signedOutTitle => 'You\'re signed out';

  @override
  String get signedInTitle => 'You\'re signed in';

  @override
  String get signInNotSetUp =>
      'Sign-in isn\'t set up in this version of the app.';

  @override
  String get checkingSignIn => 'Checking your sign-in';

  @override
  String get takesAMoment => 'This takes a moment.';

  @override
  String get signInExplained =>
      'Sign in, or create an account, on the VeloraUG sign-in page. It opens in your browser.';

  @override
  String get signIn => 'Sign in';

  @override
  String get signOut => 'Sign out';

  @override
  String get waitingForSignIn => 'Waiting for the sign-in page…';

  @override
  String get signingOut => 'Signing out…';

  @override
  String get signedInOnDevice => 'Your account is signed in on this device.';

  @override
  String get signInCancelled =>
      'Sign-in was cancelled, so you\'re still signed out.';

  @override
  String get signInBrowserFailed =>
      'The sign-in page couldn\'t open. Check that a browser is available, and on the web that pop-ups are allowed, then try again.';

  @override
  String get signInDenied =>
      'You didn\'t allow VeloraUG to use your account, so you\'re still signed out.';

  @override
  String get signInTimedOut =>
      'The sign-in timed out. Press Sign in to start again.';

  @override
  String get signInNetwork =>
      'VeloraUG couldn\'t reach the sign-in service. Check your connection and try again.';

  @override
  String get signInUnverified =>
      'The sign-in couldn\'t be verified, so it was stopped. Please try again.';

  @override
  String get signInTryAgain => 'The sign-in didn\'t finish. Please try again.';

  @override
  String get sessionEnded =>
      'Your sign-in has ended. Sign in again to continue.';

  @override
  String get signedOutNotice => 'You\'re signed out.';

  @override
  String get signedOutOffline =>
      'You\'re signed out on this device. VeloraUG couldn\'t reach the sign-in service, so the browser may still remember you. On a shared device, sign in and out again when you are online.';

  @override
  String get signedOutBrowserKept =>
      'You\'re signed out on this device, but the browser sign-out didn\'t finish, so the browser may still remember you. On a shared device, sign in and out again.';

  @override
  String get yourProfile => 'Your profile';

  @override
  String get loadingProfile => 'Loading your profile…';

  @override
  String get noDisplayName => 'You haven\'t set a display name yet.';

  @override
  String displayNameIs(String name) {
    return 'Your display name is $name.';
  }

  @override
  String get displayName => 'Display name';

  @override
  String displayNameHelp(int max) {
    return 'Up to $max characters. Leave it empty to remove it.';
  }

  @override
  String nameTooLong(int max) {
    return 'Use $max characters or fewer.';
  }

  @override
  String get nameRemoved => 'Your name was removed.';

  @override
  String get saveName => 'Save name';

  @override
  String get profileSignedOut => 'Sign in to see your profile.';

  @override
  String get profileInvalidName => 'Use 1 to 80 characters for your name.';

  @override
  String get adminNotSetUp =>
      'The admin screens aren\'t set up in this version of the app.';

  @override
  String get adminSignedOut => 'Sign in as an admin to do this.';

  @override
  String get adminNotFound =>
      'That no longer exists. Refresh to see the latest.';

  @override
  String get adminConflict => 'That can\'t be done right now.';

  @override
  String get adminInvalid => 'VeloraUG refused that.';

  @override
  String get adminBadImage => 'Use a JPEG, PNG or WebP image of at most 2 MB.';

  @override
  String get adminLoadFailed => 'Couldn\'t load this';

  @override
  String get adminDrafts => 'Drafts';

  @override
  String get adminVjs => 'VJs';

  @override
  String get adminSettings => 'Settings';

  @override
  String get statusDraft => 'Draft';

  @override
  String get statusPublished => 'Published';

  @override
  String get statusHidden => 'Hidden';

  @override
  String get testFilm => 'Test film';

  @override
  String get noVjYet => 'No VJ yet';

  @override
  String get needed => 'Needed';

  @override
  String get adminDraftsIntro =>
      'Drafts, hidden titles, and series with new episodes waiting. Each says what it still needs.';

  @override
  String get newDraft => 'New draft';

  @override
  String get noDraftsTitle => 'No drafts';

  @override
  String get noDraftsMessage =>
      'Start a draft for each translated movie or series, then upload its video with the key it gives you.';

  @override
  String stillNeeds(String list) {
    return 'Still needs: $list';
  }

  @override
  String episodesWaiting(int count) {
    String _temp0 = intl.Intl.pluralLogic(
      count,
      locale: localeName,
      other: '$count episodes waiting for approval',
      one: '1 episode waiting for approval',
    );
    return '$_temp0';
  }

  @override
  String get readyToPublish => 'Ready to publish.';

  @override
  String get newDraftIntro =>
      'Give the title as the VJ\'s edition is known. Details, poster and VJ credit come after the video is uploaded.';

  @override
  String get titleAsSubmitted => 'Title';

  @override
  String get titleAsSubmittedHelp =>
      'Shown to viewers. TMDB is searched with it.';

  @override
  String get language => 'Language';

  @override
  String get yearOptional => 'Year (optional)';

  @override
  String get season => 'Season';

  @override
  String get episode => 'Episode';

  @override
  String get episodeTitleOptional => 'Episode title (optional)';

  @override
  String get startDraft => 'Start draft';

  @override
  String get uploadKeyTitle => 'Upload key';

  @override
  String get uploadKeyOnce =>
      'Copy this key now. It is shown only once, and VeloraUG doesn\'t keep it.';

  @override
  String uploadKeyExpires(String date) {
    return 'It works until $date, for one upload.';
  }

  @override
  String get uploadKeyHowTo =>
      'Upload the video with: python tools/veloraug_upload.py <file>, and paste the key when asked.';

  @override
  String get draft => 'Draft';

  @override
  String get renameTitle => 'Change the title';

  @override
  String get displayTitle => 'Title shown to viewers';

  @override
  String get video => 'Video';

  @override
  String get videosIntro =>
      'Preview each video before confirming its VJ credit.';

  @override
  String get addEpisode => 'Add episode';

  @override
  String get movieVideo => 'The movie';

  @override
  String episodeShort(int season, int episode) {
    return 'S$season E$episode';
  }

  @override
  String get approved => 'Approved';

  @override
  String get waitingApproval => 'Waiting for approval';

  @override
  String fileName(String name) {
    return 'File: $name';
  }

  @override
  String fileTags(String tags) {
    return 'Tags: $tags';
  }

  @override
  String get preview => 'Preview';

  @override
  String get approveEpisode => 'Approve episode';

  @override
  String get episodeApproved => 'Episode approved. Viewers can now watch it.';

  @override
  String get newUploadKey => 'New upload key';

  @override
  String get keyLabel => 'Who it\'s for';

  @override
  String get keyLabelHelp =>
      'A name to tell keys apart, such as \"Owner\" or \"Better copy\".';

  @override
  String get keyLabelDefault => 'Owner';

  @override
  String keyLine(String label, String date) {
    return 'Key \"$label\", unused, until $date';
  }

  @override
  String get revoke => 'Revoke';

  @override
  String get revokeKeyTitle => 'Revoke this key?';

  @override
  String revokeKeyMessage(String label) {
    return 'The key \"$label\" will stop working at once.';
  }

  @override
  String get keyRevoked => 'Key revoked.';

  @override
  String get videoNone => 'Not uploaded';

  @override
  String get videoUploading => 'Uploading';

  @override
  String get videoChecking => 'Checking';

  @override
  String get videoConverting => 'Converting';

  @override
  String get videoReady => 'Ready';

  @override
  String get videoRefused => 'Refused';

  @override
  String get videoFailed => 'Failed';

  @override
  String get videoRemoved => 'Removed';

  @override
  String get details => 'Details';

  @override
  String get lookupWaiting => 'TMDB is searched once the video is ready.';

  @override
  String get lookupClear => 'TMDB found a clear match, filled in below.';

  @override
  String get lookupChoose =>
      'TMDB found several possible titles. Choose the right one.';

  @override
  String get lookupNone =>
      'TMDB found nothing. Search again with another title, give a TMDB ID, or type the details in.';

  @override
  String get lookupFailed =>
      'TMDB couldn\'t be reached. Search again, or type the details in.';

  @override
  String get lookupChosen => 'Details chosen from TMDB.';

  @override
  String get lookupManual => 'Details typed in.';

  @override
  String tmdbId(int id) {
    return 'TMDB $id';
  }

  @override
  String get useThis => 'Use this';

  @override
  String get searchTmdbAgain => 'Search TMDB again';

  @override
  String get titleToSearch => 'Title to search';

  @override
  String get titleToSearchHelp =>
      'Without the VJ\'s name or words like \"translated\".';

  @override
  String get useTmdbId => 'Use a TMDB ID';

  @override
  String get tmdbIdLabel => 'TMDB ID';

  @override
  String get tmdbIdHelpMovie =>
      'The number in the movie\'s address on themoviedb.org.';

  @override
  String get tmdbIdHelpSeries =>
      'The number in the series\' address on themoviedb.org.';

  @override
  String get typeDetails => 'Type the details in';

  @override
  String get originalTitle => 'Original title';

  @override
  String get runtimeOptional => 'Length in minutes (optional)';

  @override
  String get genresOptional => 'Genres (optional)';

  @override
  String get genresHelp => 'Separated by commas, such as: Action, Drama';

  @override
  String get overviewOptional => 'Description (optional)';

  @override
  String get poster => 'Poster';

  @override
  String get showTmdbPosters => 'Show TMDB\'s posters';

  @override
  String get uploadPoster => 'Upload a poster';

  @override
  String get noTmdbPosters =>
      'TMDB has no English posters for this title. Upload one instead.';

  @override
  String get choosePoster => 'Use this poster';

  @override
  String get posterUploaded => 'Poster uploaded and chosen.';

  @override
  String get imageTooBig => 'That image is over 2 MB. Use a smaller one.';

  @override
  String get vjCredit => 'VJ credit';

  @override
  String get creditIntro =>
      'Nothing is credited until you confirm it. Preview the video first: a wrong credit is a real harm to a VJ.';

  @override
  String creditedTo(String name) {
    return 'Credited to $name.';
  }

  @override
  String get suggestions => 'Suggested from the file';

  @override
  String get noSuggestions =>
      'The file names no known VJ. Choose one, or add a new VJ.';

  @override
  String suggestionLine(String name, String foundIn) {
    return '$name, found in $foundIn';
  }

  @override
  String get creditThisVj => 'Credit this VJ';

  @override
  String addAndCredit(String name) {
    return 'Add $name and credit them';
  }

  @override
  String get chooseVj => 'Choose a VJ';

  @override
  String get addNewVj => 'Add a new VJ';

  @override
  String get vjName => 'VJ\'s name';

  @override
  String get confirmCreditTitle => 'Confirm the VJ credit';

  @override
  String confirmCreditMessage(String name, String title) {
    return 'Credit $name for \"$title\"? Confirm only after previewing the video.';
  }

  @override
  String get confirmCredit => 'Confirm credit';

  @override
  String get missingVideo => 'a ready video';

  @override
  String get missingDetails => 'details, from TMDB or typed in';

  @override
  String get missingPoster => 'a chosen poster';

  @override
  String get missingCredit => 'a confirmed VJ credit';

  @override
  String get publishing => 'Publishing';

  @override
  String get cantPublishYet => 'This can\'t be published yet. It still needs:';

  @override
  String get publishedExplained =>
      'Viewers can see this. New episodes wait for your approval.';

  @override
  String get publish => 'Publish';

  @override
  String get publishedNow => 'Published. Viewers can now see it.';

  @override
  String get hide => 'Hide';

  @override
  String get hideTitle => 'Hide this title?';

  @override
  String get hideMessage =>
      'Viewers won\'t see it, and anyone watching it is stopped. You can publish it again later.';

  @override
  String get hiddenNow => 'Hidden from viewers.';

  @override
  String get adminVjsIntro =>
      'Every VJ, published or not. Other spellings help suggest the credit from a file\'s name.';

  @override
  String get addVj => 'Add a VJ';

  @override
  String get editVj => 'Change this VJ';

  @override
  String get noVjsTitle => 'No VJs yet';

  @override
  String get noVjsMessage => 'Add a VJ here, or while confirming a credit.';

  @override
  String publishedCount(int count) {
    String _temp0 = intl.Intl.pluralLogic(
      count,
      locale: localeName,
      other: '$count published',
      one: '1 published',
      zero: 'Nothing published',
    );
    return '$_temp0';
  }

  @override
  String alsoSpelled(String names) {
    return 'Also: $names';
  }

  @override
  String get uploadPhoto => 'Upload a photo';

  @override
  String get photoUploaded => 'Photo uploaded.';

  @override
  String get photoAfterAdding => 'Add the VJ first, then their photo.';

  @override
  String get vjNameHelp =>
      'As viewers know them, such as \"VJ Junior\". Shown on posters.';

  @override
  String get otherSpellings => 'Other spellings (optional)';

  @override
  String get otherSpellingsHelp =>
      'Separated by commas, as they appear in file names.';

  @override
  String get bio => 'Biography (optional)';

  @override
  String get admins => 'Admins';

  @override
  String get adminsIntro =>
      'Admins can publish titles and add or remove other admins. The last admin can\'t be removed.';

  @override
  String addedOn(String date) {
    return 'Added on $date';
  }

  @override
  String addedByOn(String email, String date) {
    return 'Added by $email on $date';
  }

  @override
  String get lastAdmin => 'Last admin';

  @override
  String get adminEmail => 'Email of the new admin';

  @override
  String get adminEmailHelp =>
      'They must have signed in to VeloraUG once, and confirmed this email.';

  @override
  String get enterEmail => 'Enter an email address.';

  @override
  String get addAdmin => 'Add admin';

  @override
  String adminAdded(String email) {
    return '$email is now an admin.';
  }

  @override
  String adminRemoved(String who) {
    return '$who is no longer an admin.';
  }

  @override
  String get removeAdminTitle => 'Remove this admin?';

  @override
  String removeAdminMessage(String who) {
    return '$who will no longer see the admin screens.';
  }

  @override
  String get languages => 'Languages';

  @override
  String get languagesIntro =>
      'Editions can be in any of these. Browsing by language appears once a second language has something published.';

  @override
  String get languageCode => 'Language code';

  @override
  String get languageCodeHelp =>
      'Two or three letters, such as \"nyn\" for Runyankole.';

  @override
  String get languageCodeInvalid => 'Use two or three letters.';

  @override
  String get languageName => 'Language name';

  @override
  String get addLanguage => 'Add language';

  @override
  String languageAdded(String name) {
    return '$name added.';
  }

  @override
  String get adminUploads => 'Uploads';

  @override
  String get adminUploadsIntro =>
      'Upload videos from this browser. Each file becomes a draft, or an episode of a series, and carries on after a lost connection, a closed tab or a power cut.';

  @override
  String get uploadsNotSetUpTitle => 'Uploading isn\'t set up';

  @override
  String get uploadsNotSetUpMessage =>
      'This build has no upload address. Upload with tools/veloraug_upload.py instead, or set UPLOAD_BASE_URL.';

  @override
  String get dropVideosHere => 'Drag video files here';

  @override
  String get dropToAdd => 'Drop to add them';

  @override
  String get chooseFiles => 'Choose files';

  @override
  String get chooseFile => 'Choose the file';

  @override
  String get uploadsHowItWorks =>
      'Two upload at a time. If the connection drops, they carry on by themselves. If this page closes, open Uploads again to carry on from where they stopped.';

  @override
  String get namingGuideTitle => 'How to name files';

  @override
  String get namingGuideIntro =>
      'Name each file with the VJ first, so files sort and search by VJ, and the upload screen fills everything in:';

  @override
  String get namingGuideMovie => 'VJ Junior - Commando (1985).mp4';

  @override
  String get namingGuideEpisode => 'VJ Junior - Prison Break S01E02.mp4';

  @override
  String get namingGuideRules =>
      '\"VJ\" and the VJ\'s name, then \" - \", then the title. A movie\'s year in brackets. An episode\'s season and number as S01E02. Words like HD, 720p and Luganda are ignored.';

  @override
  String reviewUploadsTitle(int count) {
    String _temp0 = intl.Intl.pluralLogic(
      count,
      locale: localeName,
      other: '$count files',
      one: '1 file',
    );
    return 'Check $_temp0 before uploading';
  }

  @override
  String get reviewUploadsIntro =>
      'Each row was filled in from the file\'s name. Change anything that\'s wrong. Choosing a VJ here, then starting, confirms their credit.';

  @override
  String get kind => 'Movie or series';

  @override
  String get addToSeries => 'Series';

  @override
  String get newSeries => 'A new series';

  @override
  String get leaveOut => 'Leave this file out';

  @override
  String episodeGoesTo(String title, String vj) {
    return 'Added to $title, by $vj.';
  }

  @override
  String reviewUnknownVj(String vj) {
    return 'The file names $vj, who isn\'t a VJ here yet. Add them on the draft\'s page once it uploads, or choose a VJ.';
  }

  @override
  String get reviewVjCredited => 'This VJ is credited when the draft is made.';

  @override
  String get reviewNeedsTitle => 'Give it a title.';

  @override
  String get reviewBadYear => 'The year must be between 1900 and 2100.';

  @override
  String get reviewNeedsEpisode => 'Give the season and episode numbers.';

  @override
  String reviewEpisodeExists(int season, int episode) {
    return 'This series already has season $season, episode $episode.';
  }

  @override
  String reviewEpisodeTwice(int season, int episode) {
    return 'Season $season, episode $episode is in this list twice.';
  }

  @override
  String startUploads(int count) {
    String _temp0 = intl.Intl.pluralLogic(
      count,
      locale: localeName,
      other: 'Start $count uploads',
      one: 'Start the upload',
    );
    return '$_temp0';
  }

  @override
  String get uploadsListTitle => 'Uploads';

  @override
  String get allVjs => 'All VJs';

  @override
  String get clearFinished => 'Clear finished';

  @override
  String uploadsResumedFromDrop(int count) {
    String _temp0 = intl.Intl.pluralLogic(
      count,
      locale: localeName,
      other: 'Carrying on with $count unfinished uploads.',
      one: 'Carrying on with 1 unfinished upload.',
    );
    return '$_temp0';
  }

  @override
  String uploadsNotVideos(int count) {
    String _temp0 = intl.Intl.pluralLogic(
      count,
      locale: localeName,
      other: '$count files aren\'t videos, and were left out.',
      one: '1 file isn\'t a video, and was left out.',
    );
    return '$_temp0';
  }

  @override
  String get uploadNeedsFile => 'Needs its file';

  @override
  String get uploadQueued => 'Waiting';

  @override
  String get uploadStarting => 'Starting';

  @override
  String get uploadUploading => 'Uploading';

  @override
  String get uploadPaused => 'Paused';

  @override
  String get uploadRetrying => 'Connection lost';

  @override
  String get uploadOffline => 'Offline';

  @override
  String get uploadFinished => 'Uploaded';

  @override
  String get uploadFailed => 'Stopped';

  @override
  String get uploadRemoving => 'Removing';

  @override
  String uploadPercent(int percent) {
    return '$percent%';
  }

  @override
  String uploadBytesOf(String sent, String size) {
    return '$sent of $size';
  }

  @override
  String uploadSpeed(String speed) {
    return '$speed/s';
  }

  @override
  String uploadHoursLeft(int hours, int minutes) {
    return '$hours h $minutes min left';
  }

  @override
  String uploadMinutesLeft(int minutes) {
    return '$minutes min left';
  }

  @override
  String uploadSecondsLeft(int seconds) {
    return '$seconds s left';
  }

  @override
  String uploadNeedsFileResume(int percent) {
    return 'Stopped at $percent% when the page closed. Press Resume to carry on from there.';
  }

  @override
  String uploadNeedsFileDrop(int percent, String file) {
    return 'Stopped at $percent% when the page closed. Drop or choose $file again to carry on from there.';
  }

  @override
  String get uploadWaitingTurn => 'Waiting its turn.';

  @override
  String get uploadPreparing => 'Making the draft and starting the upload.';

  @override
  String uploadPausedAt(int percent) {
    return 'Paused at $percent%. Nothing is lost.';
  }

  @override
  String uploadRetryIn(int percent, int seconds) {
    return 'Stopped at $percent%. Trying again in $seconds s.';
  }

  @override
  String uploadWaitingNetwork(int percent) {
    return 'Stopped at $percent%. Carries on when the network is back.';
  }

  @override
  String get uploadDone =>
      'Uploaded. It is checked and converted next: see its draft.';

  @override
  String get uploadRemovingPart => 'Stopping, and deleting the part uploaded.';

  @override
  String get uploadKeyRefused =>
      'The server refused the upload key twice. Try again for a new one.';

  @override
  String get uploadTooLarge =>
      'The file is larger than 50 GB, VeloraUG\'s limit.';

  @override
  String get uploadRemoveFailed =>
      'Couldn\'t reach the server to delete the part uploaded. Remove it again.';

  @override
  String get uploadUnexpected => 'The upload stopped unexpectedly. Try again.';

  @override
  String get uploadFileChanged =>
      'That isn\'t the same file: its size or date has changed. Choose the file that was uploading.';

  @override
  String get uploadFileUnreadable =>
      'The browser didn\'t give access to the file. Press Resume and allow it, or drop the file again.';

  @override
  String get uploadRestarted =>
      'The server had lost this upload, so it started again from the beginning.';

  @override
  String uploadCreditFailed(String reason) {
    return 'The VJ wasn\'t credited: $reason Credit them on the draft\'s page.';
  }

  @override
  String uploadProgressLabel(String file) {
    return 'Upload of $file';
  }

  @override
  String get resume => 'Resume';

  @override
  String get tryNow => 'Try now';

  @override
  String get removeAgain => 'Remove again';

  @override
  String get openDraft => 'Open draft';

  @override
  String get removeUploadTitle => 'Remove this upload?';

  @override
  String get removeUploadMessage =>
      'It stops, and the part uploaded is deleted from the server. Its draft stays in Drafts.';

  @override
  String get quality => 'Quality';

  @override
  String get qualityAuto => 'Auto';

  @override
  String get qualityAutoHelp => 'Changes with your connection';

  @override
  String get qualityHd => 'HD';

  @override
  String qualityNow(String quality) {
    return 'Quality: $quality';
  }

  @override
  String get yourPass => 'Your pass';

  @override
  String passActiveUntil(String date) {
    return 'Your pass runs until $date.';
  }

  @override
  String passQueuedUntil(String date) {
    return 'With the pass you bought next, you can watch until $date.';
  }

  @override
  String get noPass => 'You don\'t have a pass.';

  @override
  String get passIntro =>
      'A pass lets you watch everything on VeloraUG until it ends. You pay right here in the app, by mobile money or card, through Pesapal.';

  @override
  String get passChecking =>
      'A payment is still being checked. It shows here once it has gone through.';

  @override
  String get passCouldNotLoad => 'Couldn\'t check your pass.';

  @override
  String get buyAPass => 'Buy a pass';

  @override
  String get buyAnotherPass => 'Buy another pass';

  @override
  String get choosePass => 'Choose a pass';

  @override
  String get passDay => '1 day';

  @override
  String get passWeek => '1 week';

  @override
  String get passMonth => '1 month';

  @override
  String passDays(int days) {
    return '$days days';
  }

  @override
  String passPrice(String amount) {
    return 'UGX $amount';
  }

  @override
  String get noPassesForSale => 'No passes are for sale right now.';

  @override
  String get phoneForPayment => 'Phone number';

  @override
  String get phoneForPaymentHelp =>
      'Pesapal needs a phone number or an email for your payment.';

  @override
  String get phoneNotValid => 'Enter a phone number, such as 0772 123 456.';

  @override
  String get payWithPesapal => 'Pay with Pesapal';

  @override
  String get startingPayment => 'Starting your payment';

  @override
  String get finishPaying => 'Finish paying in your browser';

  @override
  String get finishPayingHelp =>
      'Pesapal\'s page has opened in a new tab or in your browser. Come back here once you\'ve paid: this page checks by itself.';

  @override
  String get openPesapalAgain => 'Open Pesapal again';

  @override
  String get payingTitle => 'Pay for your plan';

  @override
  String get payHereHelp =>
      'Choose MTN Mobile Money, Airtel Money or a card below. For mobile money, enter your number, then approve the prompt on your phone with your PIN. This page moves on by itself once you\'ve paid.';

  @override
  String get paymentFormLabel => 'Pesapal payment form';

  @override
  String get paymentFormCouldNotLoad =>
      'Couldn\'t load the payment form. Check your connection and try again.';

  @override
  String get payInBrowser => 'Pay in my browser instead';

  @override
  String get payHereAgain => 'Pay here in the app';

  @override
  String get tryPayingAgain => 'Try paying again';

  @override
  String get lastTryFailedHere =>
      'That try didn\'t go through. You can try again below, with another number or a card, or choose a plan again.';

  @override
  String get confirmingPaymentHelp =>
      'Pesapal has finished. We\'re confirming your payment, which usually takes a few seconds.';

  @override
  String get checkAgain => 'Check again';

  @override
  String get checkingPayment => 'Checking your payment';

  @override
  String get paymentFailedTitle => 'That payment didn\'t go through';

  @override
  String get paymentFailedHelp =>
      'You can try again, with another number or a card, or choose a pass again.';

  @override
  String get paymentGivenUp =>
      'This payment wasn\'t completed. Choose a pass to try again.';

  @override
  String get stillWaitingTitle => 'Still waiting for Pesapal';

  @override
  String get stillWaitingHelp =>
      'We haven\'t heard from Pesapal yet. If you paid, your pass shows on the Account tab once it has been checked.';

  @override
  String get passReadyTitle => 'Your pass is ready';

  @override
  String passReadyUntil(String date) {
    return 'You can watch until $date.';
  }

  @override
  String get carryOnWatching => 'Carry on watching';

  @override
  String get passNotForSale =>
      'This pass isn\'t for sale any more. Choose another.';

  @override
  String get paymentsUnavailable =>
      'Payments aren\'t available right now. Try again in a few minutes.';

  @override
  String get passSignInNeeded => 'Sign in to buy a pass.';

  @override
  String get couldNotOpenPesapal =>
      'Couldn\'t open your browser. You can pay here in the app instead.';

  @override
  String get passNeededTitle => 'You need a pass to watch';

  @override
  String get passNeededMessage => 'Buy a pass to watch everything on VeloraUG.';

  @override
  String get passEndedTitle => 'Your pass has ended';

  @override
  String get passEndedMessage =>
      'Buy another pass to carry on from where you were.';

  @override
  String get passPrices => 'Pass prices';

  @override
  String get passPricesIntro =>
      'Prices are in Uganda shillings. Leave one empty to stop selling that pass.';

  @override
  String priceUgx(String pass) {
    return 'Price for $pass (UGX)';
  }

  @override
  String get priceNotValid =>
      'Enter a whole number from 500 to 10,000,000, or leave it empty.';

  @override
  String get savePrices => 'Save prices';

  @override
  String get pricesSaved => 'Prices saved.';

  @override
  String get choosePlanTitle => 'Choose your plan';

  @override
  String get choosePlanIntro =>
      'Every plan unlocks the whole VeloraUG catalogue. Pay once, right here in the app, with MTN Mobile Money, Airtel Money or a card. Nothing renews by itself.';

  @override
  String get mostPopular => 'Most popular';

  @override
  String planDays(int days) {
    String _temp0 = intl.Intl.pluralLogic(
      days,
      locale: localeName,
      other: '$days days',
      one: '1 day',
    );
    return '$_temp0';
  }

  @override
  String planDevices(int count) {
    String _temp0 = intl.Intl.pluralLogic(
      count,
      locale: localeName,
      other: '$count registered devices',
      one: '1 registered device',
    );
    return '$_temp0';
  }

  @override
  String planStreams(int count) {
    String _temp0 = intl.Intl.pluralLogic(
      count,
      locale: localeName,
      other: '$count screens at a time',
      one: '1 screen at a time',
    );
    return '$_temp0';
  }

  @override
  String get planBenefitCatalogue => 'Every published movie and series';

  @override
  String get planBenefitPlatforms => 'Watch on the web and on Android';

  @override
  String get planBenefitNoRenewal => 'No automatic renewal';

  @override
  String payPlan(String price) {
    return 'Pay $price';
  }

  @override
  String planCardLabel(String plan, String price, String duration) {
    return '$plan, $price, $duration';
  }

  @override
  String get planQueuedNote =>
      'You have a plan running. A new one starts when it ends, so you keep every day you paid for.';

  @override
  String get paymentSecureNote =>
      'Payments are handled securely by Pesapal. VeloraUG never sees your mobile money PIN or card number.';

  @override
  String get tooManyAttempts =>
      'Too many attempts. Wait a moment and try again.';

  @override
  String get myMembership => 'My membership';

  @override
  String get membershipActive => 'Active';

  @override
  String get membershipNone => 'No active plan';

  @override
  String get membershipNoneHelp =>
      'Choose a plan to start watching everything on VeloraUG.';

  @override
  String get membershipChecking => 'Payment being checked';

  @override
  String membershipStarted(String date) {
    return 'Started $date';
  }

  @override
  String membershipExpires(String date) {
    return 'Expires $date';
  }

  @override
  String timeLeftDays(int days) {
    String _temp0 = intl.Intl.pluralLogic(
      days,
      locale: localeName,
      other: '$days days left',
      one: '1 day left',
    );
    return '$_temp0';
  }

  @override
  String timeLeftHours(int hours) {
    String _temp0 = intl.Intl.pluralLogic(
      hours,
      locale: localeName,
      other: '$hours hours left',
      one: '1 hour left',
    );
    return '$_temp0';
  }

  @override
  String timeLeftMinutes(int minutes) {
    String _temp0 = intl.Intl.pluralLogic(
      minutes,
      locale: localeName,
      other: '$minutes minutes left',
      one: '1 minute left',
    );
    return '$_temp0';
  }

  @override
  String membershipQueued(String plan, String date) {
    return 'Next: $plan, from $date';
  }

  @override
  String get renewPlan => 'Renew';

  @override
  String get changePlan => 'Change plan';

  @override
  String get choosePlan => 'Choose a plan';

  @override
  String get myDevices => 'My devices';

  @override
  String devicesAllowance(int count) {
    String _temp0 = intl.Intl.pluralLogic(
      count,
      locale: localeName,
      other: 'Your plan allows $count registered devices.',
      one: 'Your plan allows 1 registered device.',
    );
    return '$_temp0';
  }

  @override
  String get devicesNone => 'No devices yet';

  @override
  String devicesOverLimit(int count) {
    String _temp0 = intl.Intl.pluralLogic(
      count,
      locale: localeName,
      other:
          'Your plan now allows $count devices. Remove the ones you no longer use to keep watching.',
      one: 'Your plan now allows 1 device. Remove the ones you no longer use to keep watching.',
    );
    return '$_temp0';
  }

  @override
  String get devicesPolicy =>
      'Removing a device frees its place at once. To stop sharing, up to 3 replacement devices can be added every 30 days.';

  @override
  String get thisDevice => 'This device';

  @override
  String lastActive(String date) {
    return 'Last active $date';
  }

  @override
  String get removeDevice => 'Remove';

  @override
  String get removeDeviceTitle => 'Remove this device?';

  @override
  String removeDeviceMessage(String device) {
    return '$device stops playing within a minute. It can register again later, as a new device.';
  }

  @override
  String get deviceRemovedNotice => 'Device removed.';

  @override
  String get renameDevice => 'Rename';

  @override
  String get deviceName => 'Device name';

  @override
  String get deviceRenamed => 'Name saved.';

  @override
  String get platformWeb => 'Web browser';

  @override
  String get platformAndroid => 'Android';

  @override
  String get platformOther => 'Other device';

  @override
  String get devicesCouldNotLoad => 'Couldn\'t load your devices.';

  @override
  String get playingNow => 'Playing now';

  @override
  String playingOn(String device, String time) {
    return 'On $device since $time';
  }

  @override
  String get stopPlayback => 'Stop';

  @override
  String sessionStoppedNotice(String device) {
    return 'Playback stopped on $device.';
  }

  @override
  String get paymentsHeading => 'Payments';

  @override
  String get paymentsNone => 'No payments yet';

  @override
  String get paymentsCouldNotLoad => 'Couldn\'t load your payments.';

  @override
  String get paymentStateCompleted => 'Paid';

  @override
  String get paymentStatePending => 'Being checked';

  @override
  String get paymentStateFailed => 'Failed';

  @override
  String get paymentStateReversed => 'Reversed';

  @override
  String get paymentStateAbandoned => 'Not completed';

  @override
  String get paymentStateRefunded => 'Refunded';

  @override
  String paymentReference(String reference) {
    return 'Ref. $reference';
  }

  @override
  String get deviceLimitTitle => 'Device limit reached';

  @override
  String get deviceLimitMessage =>
      'Every device your plan allows is registered. Remove one you no longer use, then try again.';

  @override
  String get manageDevices => 'Manage devices';

  @override
  String get streamLimitTitle => 'Playing on another device';

  @override
  String get streamLimitMessage =>
      'Every screen your plan allows is in use. Stop playback on another device to watch here.';

  @override
  String stopOnDeviceAndWatch(String device) {
    return 'Stop on $device and watch here';
  }

  @override
  String get deviceSwitchLimitMessage =>
      'This account has added too many new devices in the last 30 days. Keep watching on a registered device, or contact VeloraUG support.';

  @override
  String get sessionEndedTitle => 'Playback stopped';

  @override
  String get sessionEndedMessage =>
      'Playback was stopped from another device, or this device was removed.';

  @override
  String get watchHereAgain => 'Watch here again';

  @override
  String get adminSubscriptions => 'Subscriptions';

  @override
  String get adminOverview => 'Overview';

  @override
  String get metricActiveSubscribers => 'Active subscribers';

  @override
  String get metricRevenue => 'Revenue, last 30 days';

  @override
  String get metricFailed => 'Failed, last 30 days';

  @override
  String get metricReversed => 'Reversed, last 30 days';

  @override
  String get metricRefunded => 'Refunded, last 30 days';

  @override
  String get metricPending => 'Being checked now';

  @override
  String get metricDevices => 'Registered devices';

  @override
  String get metricPlaying => 'Playing now';

  @override
  String get adminPlans => 'Plans';

  @override
  String get adminPlansIntro =>
      'Prices are in whole Uganda shillings. A change applies to new payments only: what was already bought keeps its price, length and devices. Every change is recorded.';

  @override
  String get planOnSale => 'On sale';

  @override
  String get planFeatured => 'Featured';

  @override
  String get planLegacy => 'Legacy pass, kept for history';

  @override
  String planSummary(String duration, String devices) {
    return '$duration · $devices';
  }

  @override
  String get savePlan => 'Save';

  @override
  String planSaved(String plan) {
    return '$plan saved.';
  }

  @override
  String get adminPayments => 'Payments';

  @override
  String get paymentsFilterAll => 'All';

  @override
  String get adminSubscribers => 'Active subscribers';

  @override
  String get subscribersNone => 'No one has an active plan.';

  @override
  String subscriberLine(String plan, String date, String devices) {
    return '$plan until $date · $devices';
  }

  @override
  String get adminDevicesOf => 'Devices';

  @override
  String get markRefunded => 'Mark refunded';

  @override
  String get markRefundedTitle => 'Mark this payment refunded?';

  @override
  String markRefundedMessage(String plan, String amount, String customer) {
    return 'Do this only after refunding $amount in full on Pesapal: Pesapal never tells VeloraUG about refunds. The $plan pass bought with it ends now for $customer, and anything playing on it stops. This can\'t be undone.';
  }

  @override
  String get paymentRefundedNotice => 'Marked refunded. Its pass has ended.';

  @override
  String adminRemoveDeviceMessage(String device) {
    return '$device stops playing within a minute and its downloads are reset. The account holder can register it again, as a new device.';
  }

  @override
  String get priceHistory => 'Price history';

  @override
  String priceChange(String plan, String from, String to) {
    return '$plan: $from to $to';
  }

  @override
  String get noPrice => 'no price';

  @override
  String get downloads => 'Downloads';

  @override
  String get download => 'Download';

  @override
  String downloadEpisode(int season, int episode) {
    return 'Download season $season, episode $episode';
  }

  @override
  String get downloadPreparing => 'Getting the download ready…';

  @override
  String get downloadChooseQuality => 'Download quality';

  @override
  String get downloadKeepPhone =>
      'Saved to your phone\'s Downloads/VeloraUG folder. It\'s yours to keep, and plays in any video player.';

  @override
  String get downloadKeepBrowser =>
      'Your browser saves it to your computer\'s Downloads folder. It\'s yours to keep, and plays in any video player.';

  @override
  String downloadAbout(String size) {
    return 'About $size';
  }

  @override
  String sizeGb(String size) {
    return '$size GB';
  }

  @override
  String sizeMb(String size) {
    return '$size MB';
  }

  @override
  String downloadStartedPhone(String name) {
    return 'Downloading $name.';
  }

  @override
  String downloadStartedBrowser(String name) {
    return 'Your browser is saving $name.';
  }

  @override
  String get downloadCouldNotStart => 'Couldn\'t start the download';

  @override
  String get downloadNotReady =>
      'This can\'t be downloaded yet. Try again later.';

  @override
  String get downloadNoPermission =>
      'VeloraUG needs permission to save to your phone\'s storage. Allow it, then try again.';

  @override
  String get downloadStartFailed =>
      'Your phone couldn\'t start the download. Try again.';

  @override
  String downloadingPercent(int percent) {
    return 'Downloading $percent%';
  }

  @override
  String get downloadQueued => 'Waiting to download';

  @override
  String get downloadPaused => 'Waiting for a connection';

  @override
  String get downloaded => 'Downloaded';

  @override
  String get downloadFailed => 'Download failed';

  @override
  String get downloadNoRoom =>
      'Your phone is full. Free up some room, then download it again.';

  @override
  String get openDownload => 'Open';

  @override
  String openDownloadNamed(String title) {
    return 'Open $title';
  }

  @override
  String get openDownloadFailed =>
      'This file can\'t be opened. It may have been deleted, or no app on this phone plays videos.';

  @override
  String get downloadAgain => 'Download again';

  @override
  String get deleteDownload => 'Delete download';

  @override
  String get deleteDownloadTitle => 'Delete this download?';

  @override
  String deleteDownloadMessage(String name) {
    return '$name will be deleted from your phone.';
  }

  @override
  String get delete => 'Delete';

  @override
  String get downloadsEmptyTitle => 'No downloads yet';

  @override
  String get downloadsEmptyMessage =>
      'Download movies and episodes to keep them on your phone. Look for Download on a movie or an episode.';

  @override
  String downloadsUsed(String size) {
    return '$size on this phone';
  }

  @override
  String get downloadsFolderNote =>
      'Downloads are saved to your phone\'s Downloads/VeloraUG folder. They\'re yours to keep, and play in any video player, even without VeloraUG.';

  @override
  String get startingApp => 'Starting VeloraUG';

  @override
  String get filter => 'Filter';

  @override
  String get searchShortcut => 'Search titles';

  @override
  String get loadingMoreShelves => 'Loading more rows…';

  @override
  String get filterHeading => 'Filter';

  @override
  String get filterIntro =>
      'Choose what to show, then see every title that matches.';

  @override
  String get filterType => 'Type';

  @override
  String get filterAll => 'All';

  @override
  String get filterGenre => 'Genre';

  @override
  String get filterAnyGenre => 'Any genre';

  @override
  String get filterVj => 'VJ';

  @override
  String get filterAnyVj => 'Any VJ';

  @override
  String get filterLanguage => 'Language';

  @override
  String get filterAnyLanguage => 'Any language';

  @override
  String get filterClear => 'Clear';

  @override
  String get filterShowResults => 'Show results';

  @override
  String get filterAllTitles => 'All titles';

  @override
  String filterOptionsFailed(String filter) {
    return 'Couldn\'t load $filter choices';
  }

  @override
  String filterOptionsLoading(String filter) {
    return 'Loading $filter choices';
  }

  @override
  String get movieBadge => 'Movie';

  @override
  String get storyline => 'Storyline';

  @override
  String get readMore => 'Read more';

  @override
  String get readLess => 'Show less';

  @override
  String get downloadingStarted => 'Downloading';

  @override
  String get downloadWaitingToRetry => 'Waiting to try again';

  @override
  String get downloadPausedOther => 'Paused';

  @override
  String downloadBytesOf(String done, String total) {
    return '$done of $total';
  }

  @override
  String get downloadsInProgress => 'In progress';

  @override
  String get downloadsCompleted => 'Completed';

  @override
  String get downloadsFailed => 'Failed';

  @override
  String downloadsGroup(String group, int count) {
    return '$group ($count)';
  }

  @override
  String get downloadsRowHelp => 'Movies and episodes saved on this phone';

  @override
  String get membershipGroup => 'Membership';

  @override
  String get libraryGroup => 'Your library';

  @override
  String get accountGroup => 'Account';

  @override
  String get plansTitle => 'Plans & membership';

  @override
  String get plansRowHelp => 'Your plan, when it ends, renewing or changing';

  @override
  String get payments => 'Payments';

  @override
  String get historyTitle => 'Watch history';

  @override
  String get notificationsTitle => 'Notifications';

  @override
  String get profileTitle => 'Profile';

  @override
  String get settingsTitle => 'Settings';

  @override
  String get dangerZoneTitle => 'Danger zone';

  @override
  String get signInToSeeThis => 'Sign in to see this page.';

  @override
  String get androidOnlyTitle => 'Only in the Android app';

  @override
  String get androidOnlyMessage =>
      'Open VeloraUG on your Android phone to use this.';

  @override
  String get historyIntro =>
      'What you watched with this account, latest first.';

  @override
  String get historyEmptyTitle => 'Nothing watched yet';

  @override
  String get historyEmptyMessage =>
      'Movies and episodes you watch appear here. Downloads played in your phone\'s own player aren\'t included.';

  @override
  String get historyLoadFailed => 'Couldn\'t load your history';

  @override
  String watchedAt(String when) {
    return 'Watched $when';
  }

  @override
  String get notificationsIntro =>
      'Updates about your payments, plan and devices from the last 90 days.';

  @override
  String get notificationsEmptyTitle => 'No notifications';

  @override
  String get notificationsEmptyMessage =>
      'When something changes on your account, such as a payment going through, it shows here.';

  @override
  String get notificationsLoadFailed => 'Couldn\'t load your notifications';

  @override
  String notificationsUnread(int count) {
    String _temp0 = intl.Intl.pluralLogic(
      count,
      locale: localeName,
      other: '$count unread',
      one: '1 unread',
    );
    return '$_temp0';
  }

  @override
  String get clear => 'Clear';

  @override
  String get clearHistory => 'Clear history';

  @override
  String get clearHistoryTitle => 'Clear your watch history?';

  @override
  String get clearHistoryMessage =>
      'Everything you watched, and where you stopped, is removed on all your devices. This can\'t be undone.';

  @override
  String get historyCleared => 'Watch history cleared.';

  @override
  String get clearNotifications => 'Clear all';

  @override
  String get clearNotificationsTitle => 'Clear your notifications?';

  @override
  String get clearNotificationsMessage =>
      'They\'re removed from this list on all your devices. New ones still appear here.';

  @override
  String get notificationsCleared => 'Notifications cleared.';

  @override
  String get downloadHistoryTitle => 'Download history';

  @override
  String get downloadHistoryRowHelp =>
      'What you downloaded, on all your devices';

  @override
  String get downloadHistoryIntro =>
      'Movies and episodes you downloaded with a plan, on any of your devices, latest first.';

  @override
  String get downloadHistoryEmptyTitle => 'No downloads yet';

  @override
  String get downloadHistoryEmptyMessage =>
      'Movies and episodes you download with a plan appear here.';

  @override
  String get downloadHistoryLoadFailed =>
      'Couldn\'t load your download history';

  @override
  String downloadedOnDevice(String device, String when) {
    return 'Downloaded on $device, $when';
  }

  @override
  String downloadedAt(String when) {
    return 'Downloaded $when';
  }

  @override
  String get downloadNoLongerAvailable => 'No longer available to watch';

  @override
  String get clearDownloadHistory => 'Clear history';

  @override
  String get clearDownloadHistoryTitle => 'Clear your download history?';

  @override
  String get clearDownloadHistoryMessage =>
      'The list is emptied on all your devices. Your downloaded files stay where they are, and they still count towards your plan\'s downloads.';

  @override
  String get downloadHistoryCleared => 'Download history cleared.';

  @override
  String get clearDownloadsList => 'Clear list';

  @override
  String get clearDownloadsListTitle =>
      'Clear finished downloads from this list?';

  @override
  String get clearDownloadsListMessage =>
      'Finished and failed downloads leave this list. Your files stay in Downloads/VeloraUG, and still play in any video player.';

  @override
  String get markAllRead => 'Mark all as read';

  @override
  String get unread => 'Unread';

  @override
  String get yourPlan => 'your plan';

  @override
  String get aDevice => 'A device';

  @override
  String get noticePaymentCompletedTitle => 'Payment confirmed';

  @override
  String noticePaymentCompletedBody(String plan) {
    return 'Your payment for $plan went through.';
  }

  @override
  String get noticePaymentRefundedTitle => 'Payment refunded';

  @override
  String noticePaymentRefundedBody(String plan) {
    return 'Your payment for $plan was refunded, and its plan has ended.';
  }

  @override
  String get noticePassEndingTitle => 'Plan ending soon';

  @override
  String noticePassEndingBody(String plan) {
    return '$plan ends within 3 days. Renew to keep watching.';
  }

  @override
  String get noticePassEndedTitle => 'Plan ended';

  @override
  String noticePassEndedBody(String plan) {
    return '$plan has ended.';
  }

  @override
  String get noticeDeviceRemovedTitle => 'Device removed';

  @override
  String noticeDeviceRemovedBody(String device) {
    return '$device was removed from your account by VeloraUG.';
  }

  @override
  String get statusSignIn => 'Sign-in';

  @override
  String get emailVerified => 'Email verified';

  @override
  String get emailNotVerified => 'Email not verified';

  @override
  String get emailVerificationUnknown => 'Email verification unknown';

  @override
  String get statusFromSignIn =>
      'From your sign-in provider, when you last signed in.';

  @override
  String get securityGroup => 'Security and notifications';

  @override
  String get aboutGroup => 'About';

  @override
  String get myDevicesRowHelp =>
      'See and remove the devices signed in to your plan';

  @override
  String get appLockTitle => 'App lock';

  @override
  String get appLockHelp =>
      'Ask for your fingerprint, face or phone\'s screen lock to open VeloraUG.';

  @override
  String get appLockUnavailable =>
      'Set up a screen lock in your phone settings, then return here and try again.';

  @override
  String get appLockNotChanged => 'Not changed: the check was cancelled.';

  @override
  String get appLockFailed => 'That didn\'t work. Try again.';

  @override
  String get appLockLockedOut =>
      'Too many tries. Wait a moment, then try again.';

  @override
  String get appLockCancelled => 'Cancelled. Tap Unlock to try again.';

  @override
  String get appLockReasonUnlock => 'Unlock VeloraUG';

  @override
  String get appLockReasonTurnOn => 'Confirm to turn on App lock';

  @override
  String get appLockReasonTurnOff => 'Confirm to turn off App lock';

  @override
  String get appLockLockedTitle => 'VeloraUG is locked';

  @override
  String get appLockLockedMessage =>
      'Use your fingerprint, face or phone\'s screen lock to open it.';

  @override
  String get appLockUnlock => 'Unlock';

  @override
  String get appLockChecking => 'Checking…';

  @override
  String get appLockSignOutInstead => 'Can\'t unlock? Sign out';

  @override
  String get pushTitle => 'Push notifications';

  @override
  String get pushNotOnWeb =>
      'Push notifications are only offered in the Android app.';

  @override
  String get passwordResetTitle => 'Reset password';

  @override
  String get passwordResetHelp =>
      'Opens the VeloraUG sign-in page, which emails you a code.';

  @override
  String get passwordResetUnavailable =>
      'Password reset isn\'t set up in this version of the app.';

  @override
  String get shareApp => 'Share VeloraUG';

  @override
  String shareAppText(String link) {
    return 'Watch Luganda-translated movies and series on VeloraUG: $link';
  }

  @override
  String get shareAppCopied => 'Link copied.';

  @override
  String get shareAppUnavailable =>
      'Sharing isn\'t set up in this version of the app.';

  @override
  String get copyLink => 'Copy link';

  @override
  String get rateOnPlay => 'Rate on Google Play';

  @override
  String get rateOnPlayUnavailable => 'VeloraUG isn\'t on Google Play yet.';

  @override
  String get privacyPolicy => 'Privacy policy';

  @override
  String get privacyPolicyUnavailable =>
      'The privacy policy isn\'t published in the app yet.';

  @override
  String get linkCouldNotOpen => 'Couldn\'t open the link.';

  @override
  String get dangerZoneIntro =>
      'Permanently delete your VeloraUG account. This can\'t be undone.';

  @override
  String get deletionWhatGoes => 'What is deleted';

  @override
  String get deletionGoesProfile => 'Your profile and display name';

  @override
  String get deletionGoesHistory =>
      'Your watch history and notification read marks';

  @override
  String get deletionGoesDevices =>
      'Your registered devices, and anything playing on them';

  @override
  String get deletionGoesSignIn =>
      'Your sign-in account, so you can no longer sign in with it';

  @override
  String get deletionWhatStays => 'What is kept';

  @override
  String get deletionStaysPayments =>
      'Records of your payments, which the law and payment checks require';

  @override
  String get deletionStaysDownloads =>
      'Files already downloaded to this phone\'s Downloads folder: they are yours';

  @override
  String get deletionStaysPlan =>
      'Time left on a plan is not refunded by deleting';

  @override
  String get deletionUnderstand =>
      'I understand that my account will be deleted permanently.';

  @override
  String get deleteAccountButton => 'Delete my account';

  @override
  String get deletionTryAgain => 'Finish deleting my account';

  @override
  String get deletingAccount => 'Deleting…';

  @override
  String get deleteAccountConfirmTitle => 'Delete your account?';

  @override
  String get deleteAccountConfirmMessage =>
      'You\'ll be asked to sign in again to confirm it\'s you. Then your account is deleted for good.';

  @override
  String get deleteAccountConfirmButton => 'Delete';

  @override
  String get deletionDone => 'Your account has been deleted.';

  @override
  String get deletionPendingHelp =>
      'A deletion you started didn\'t finish. Nothing more was removed. You can finish it now.';

  @override
  String get deletionStatusFailed => 'Couldn\'t check account deletion';

  @override
  String get deletionUnavailableTitle =>
      'Account deletion isn\'t available yet';

  @override
  String get deletionUnavailableMessage =>
      'Deleting an account from the app isn\'t switched on yet. Nothing has been changed.';

  @override
  String get deletionIncompleteMessage =>
      'Your account couldn\'t be deleted completely. Try again: nothing more is removed until you do.';

  @override
  String get reauthNeeded => 'Sign in again to confirm it\'s you.';

  @override
  String get reauthFailed =>
      'The sign-in didn\'t finish, so nothing was deleted.';

  @override
  String get reauthDifferentAccount =>
      'You signed in with a different account, so nothing was deleted.';

  @override
  String get watchListTitle => 'Watch List';

  @override
  String get watchListAdd => 'Add to Watch List';

  @override
  String get watchListRemove => 'Remove from Watch List';

  @override
  String get watchListRetry => 'Retry Watch List';

  @override
  String get watchListLoadFailed => 'Couldn\'t load your Watch List';

  @override
  String get watchListEmpty => 'Your Watch List is empty';

  @override
  String get watchListEmptyHelp => 'Add movies or episodes to watch later.';

  @override
  String get reuseMovieQueryLength => 'Enter 2 to 120 characters to search.';

  @override
  String ratingValue(double rating) {
    final intl.NumberFormat ratingNumberFormat =
        intl.NumberFormat.decimalPatternDigits(
          locale: localeName,
          decimalDigits: 1,
        );
    final String ratingString = ratingNumberFormat.format(rating);

    return '$ratingString';
  }

  @override
  String ratingVotes(int count) {
    final intl.NumberFormat countNumberFormat = intl.NumberFormat.compact(
      locale: localeName,
    );
    final String countString = countNumberFormat.format(count);

    String _temp0 = intl.Intl.pluralLogic(
      count,
      locale: localeName,
      other: '$countString votes',
      one: '1 vote',
    );
    return '$_temp0';
  }

  @override
  String ratingSemantics(double rating) {
    final intl.NumberFormat ratingNumberFormat =
        intl.NumberFormat.decimalPatternDigits(
          locale: localeName,
          decimalDigits: 1,
        );
    final String ratingString = ratingNumberFormat.format(rating);

    return 'Rated $ratingString out of 10 on TMDB';
  }

  @override
  String ratingSemanticsWithVotes(double rating, int count) {
    final intl.NumberFormat ratingNumberFormat =
        intl.NumberFormat.decimalPatternDigits(
          locale: localeName,
          decimalDigits: 1,
        );
    final String ratingString = ratingNumberFormat.format(rating);
    final intl.NumberFormat countNumberFormat =
        intl.NumberFormat.decimalPattern(localeName);
    final String countString = countNumberFormat.format(count);

    String _temp0 = intl.Intl.pluralLogic(
      count,
      locale: localeName,
      other: '$countString votes',
      one: '1 vote',
    );
    return 'Rated $ratingString out of 10 on TMDB, from $_temp0';
  }

  @override
  String get heroEyebrow => 'Recently added';

  @override
  String get heroRegion => 'Recently added titles, slideshow';

  @override
  String heroSlide(int number, int count) {
    return 'Show title $number of $count';
  }

  @override
  String get heroPause => 'Pause slideshow';

  @override
  String get heroPlay => 'Play slideshow';

  @override
  String get watchNow => 'Watch now';

  @override
  String get heroDetails => 'Details';

  @override
  String get heroInWatchList => 'In Watch List';

  @override
  String get railsHeading => 'More like this';

  @override
  String get railsFilters => 'Show';

  @override
  String get railsAll => 'All';

  @override
  String get railsSameVj => 'Same VJ';

  @override
  String get railsSameGenre => 'Same genre';

  @override
  String get railsTopRated => 'Top rated';

  @override
  String get railsNew => 'New';

  @override
  String railMoreFromVj(String vj) {
    return 'More from $vj';
  }

  @override
  String get railMoreFromThisVj => 'More from this VJ';

  @override
  String get railRecommended => 'Recommended for you';

  @override
  String get railRecommendedSeries => 'Recommended series';

  @override
  String get railMostPopular => 'Most popular';

  @override
  String get railTrendingSeries => 'Trending series';

  @override
  String get railTopRated => 'Top rated';

  @override
  String get railRecentlyAdded => 'Recently added';

  @override
  String get railNewEpisodes => 'New episodes this week';

  @override
  String railBecauseYouWatched(String title) {
    return 'Because you watched $title';
  }

  @override
  String get railsLoadFailed => 'Couldn\'t load more titles';

  @override
  String get categoriesSection => 'Categories';

  @override
  String get categoriesIntro =>
      'Optional. Viewers can browse by category, such as Indian or Kids. Each change is saved straight away.';

  @override
  String get categoryField => 'Add a category';

  @override
  String get categoryHint => 'Type a name, then Enter or a comma';

  @override
  String categoryCount(int count, int max) {
    return '$count of $max';
  }

  @override
  String categoryTooLong(int max) {
    return 'A category is at most $max characters';
  }

  @override
  String categoriesFull(int max) {
    return 'A title has at most $max categories. Remove one to add another.';
  }

  @override
  String categoryRemove(String name) {
    return 'Remove $name';
  }

  @override
  String get categoriesNone => 'No categories yet.';

  @override
  String get categoriesSaved => 'Categories saved';

  @override
  String get indianMovies => 'Indian Movies';

  @override
  String get filterCategory => 'Category';

  @override
  String get filterAnyCategory => 'Any category';

  @override
  String get hubNoPlan => 'No plan · Choose a plan';

  @override
  String notificationsNew(int count) {
    return '$count new';
  }

  @override
  String get devicesNoneHelp =>
      'A device registers itself the first time it plays a title.';

  @override
  String get paymentsNoneHelp => 'When you buy a plan, the payment shows here.';

  @override
  String get pushComingSoon =>
      'Coming soon. Notifications still arrive in your inbox.';

  @override
  String get downloadFailedTryAgain => 'Download failed. Tap to try again';

  @override
  String episodeRowTitle(int episode, String title) {
    return '$episode · $title';
  }

  @override
  String episodeChip(int episode) {
    return 'E$episode';
  }

  @override
  String get episodeWatched => 'Watched';

  @override
  String minutesLeft(int minutes) {
    return '$minutes min left';
  }

  @override
  String percentWatched(int percent) {
    return '$percent% watched';
  }

  @override
  String get pauseAll => 'Pause all';

  @override
  String get resumeAll => 'Resume all';

  @override
  String get removeAll => 'Remove all';

  @override
  String uploadsSummary(int running, int finished, int total) {
    return '$running running · $finished of $total finished';
  }

  @override
  String removeAllUploadsTitle(int count) {
    String _temp0 = intl.Intl.pluralLogic(
      count,
      locale: localeName,
      other: 'Remove all $count uploads?',
      one: 'Remove 1 upload?',
    );
    return '$_temp0';
  }

  @override
  String get removeAllUploadsMessage =>
      'Each stops, and the part it uploaded is deleted from the server. Finished uploads are cleared from the list. Their drafts stay in Drafts.';

  @override
  String typeToConfirm(String word) {
    return 'Type $word to confirm';
  }

  @override
  String get stageQueued => 'Waiting to convert';

  @override
  String get stageChecking => 'Checking the file';

  @override
  String get stageConverting => 'Converting';

  @override
  String get stageSending => 'Sending to the server';

  @override
  String stageQueuePosition(int position) {
    return 'Number $position in line';
  }

  @override
  String get stageCheckingHelp => 'Takes a few seconds';

  @override
  String stageProgressLabel(String video, String stage) {
    return '$video: $stage';
  }

  @override
  String get deletePermanently => 'Delete permanently';

  @override
  String deleteDraftTitle(String title) {
    return 'Delete “$title”?';
  }

  @override
  String get deleteDraftMessage =>
      'This can\'t be undone. The draft, its details and every video uploaded for it are deleted from VeloraUG and the server. Uploads of it from this browser are stopped.';

  @override
  String draftDeleted(String title) {
    return '“$title” deleted';
  }

  @override
  String get deleteAllDrafts => 'Delete all drafts';

  @override
  String deleteAllDraftsTitle(int count) {
    String _temp0 = intl.Intl.pluralLogic(
      count,
      locale: localeName,
      other: 'Delete all $count drafts?',
      one: 'Delete 1 draft?',
    );
    return '$_temp0';
  }

  @override
  String get deleteAllDraftsMessage =>
      'This can\'t be undone. Every draft, with its details and videos, is deleted from VeloraUG and the server, including drafts still uploading. Published and hidden titles stay.';

  @override
  String draftsDeleted(int count) {
    String _temp0 = intl.Intl.pluralLogic(
      count,
      locale: localeName,
      other: '$count drafts deleted',
      one: '1 draft deleted',
      zero: 'No drafts to delete',
    );
    return '$_temp0';
  }

  @override
  String get noDraftsReadyMessage =>
      'Nothing has finished uploading yet. Drafts still uploading are below.';

  @override
  String andMoreVideos(int count) {
    String _temp0 = intl.Intl.pluralLogic(
      count,
      locale: localeName,
      other: 'and $count more videos',
      one: 'and 1 more video',
    );
    return '$_temp0';
  }

  @override
  String episodesStillUploading(int count) {
    String _temp0 = intl.Intl.pluralLogic(
      count,
      locale: localeName,
      other: '$count videos still uploading',
      one: '1 video still uploading',
    );
    return '$_temp0';
  }

  @override
  String get moreActions => 'More actions';

  @override
  String incompleteUploadsTitle(int count) {
    String _temp0 = intl.Intl.pluralLogic(
      count,
      locale: localeName,
      other: '$count drafts still uploading',
      one: '1 draft still uploading',
    );
    return '$_temp0';
  }

  @override
  String get incompleteUploadsIntro =>
      'Listed with the rest once their video has finished uploading.';

  @override
  String get goToUploads => 'Go to Uploads';

  @override
  String incompleteUploadingHere(int percent) {
    return 'Uploading from this browser: $percent%';
  }

  @override
  String get incompleteUploadingElsewhere =>
      'Uploading from somewhere else, or stopped part way';

  @override
  String get incompleteWaitingForVideo => 'Waiting for its video';

  @override
  String get createDraft => 'Create draft';

  @override
  String get newDraftScreenIntro =>
      'Everything here is saved when you create the draft. Only the title and VJ are needed now: the rest can be added in the draft later.';

  @override
  String get newDraftWhat => 'Movie or series';

  @override
  String get titleAndVj => 'Title and VJ';

  @override
  String get newDraftVjHelp =>
      'Credited when the draft is made. Check it: a wrong credit, once published, harms a VJ.';

  @override
  String get detailsFromTmdb => 'Find on TMDB';

  @override
  String get detailsLater => 'Later';

  @override
  String get detailsFromTmdbHelp =>
      'TMDB is searched with the title and year. A clear match fills in the details and poster; otherwise the draft lists what it found to choose from.';

  @override
  String get detailsTypedHelp =>
      'For a title TMDB doesn\'t have. Upload a poster too.';

  @override
  String get detailsLaterHelp =>
      'TMDB is searched once the video is ready, as for uploads.';

  @override
  String get changePoster => 'Choose another poster';

  @override
  String get newDraftPosterHelp =>
      'Optional. JPEG, PNG or WebP, up to 2 MB. Without one, choose from TMDB\'s posters in the draft.';

  @override
  String get episodeVideo => 'Episode video';

  @override
  String get newDraftVideoHelp =>
      'Choose the video to upload it from this browser, with the draft\'s own key. Without one, you get an upload key to give whoever has the file.';

  @override
  String get newDraftVideoQueued =>
      'It uploads in the Uploads tab once the draft is created. You can pause or resume it there.';

  @override
  String get newDraftKeyOnly =>
      'Uploading isn\'t set up in this browser. You get an upload key to give whoever has the file.';

  @override
  String get newDraftMade => 'Draft created';

  @override
  String get newDraftMadeUploading => 'Draft created. Its video is uploading.';

  @override
  String newDraftMadeWithProblems(String problems) {
    return 'Draft created, but some parts weren\'t saved. Add them in the draft:\n$problems';
  }

  @override
  String get adminLibrary => 'Library';

  @override
  String get adminLibraryIntro =>
      'Every title viewers can see, or once could. Open one to change its details, or hide, withdraw or delete it.';

  @override
  String get libraryAll => 'All';

  @override
  String get librarySearch => 'Search titles and VJs';

  @override
  String libraryCount(int count) {
    String _temp0 = intl.Intl.pluralLogic(
      count,
      locale: localeName,
      other: '$count titles',
      one: '1 title',
      zero: 'No titles',
    );
    return '$_temp0';
  }

  @override
  String get libraryEmptyTitle => 'Nothing here yet';

  @override
  String get libraryEmptyMessage =>
      'Titles appear here once they are published.';

  @override
  String get libraryNoMatches => 'No titles match. Try other words or filters.';

  @override
  String loadMore(int count) {
    return 'Show more ($count left)';
  }

  @override
  String get seriesPlural => 'Series';

  @override
  String get sortBy => 'Sort by';

  @override
  String get sortNewest => 'Newest';

  @override
  String get sortOldest => 'Oldest';

  @override
  String get sortTitle => 'Title, A to Z';

  @override
  String get sortViewers => 'Most viewers';

  @override
  String get sortUpdated => 'Recently changed';

  @override
  String get statusWithdrawn => 'Withdrawn';

  @override
  String publishedOn(String date) {
    return 'Published $date';
  }

  @override
  String viewersLately(int count, int days) {
    String _temp0 = intl.Intl.pluralLogic(
      count,
      locale: localeName,
      other: '$count viewers in $days days',
      one: '1 viewer in $days days',
    );
    return '$_temp0';
  }

  @override
  String episodeCount(int count) {
    String _temp0 = intl.Intl.pluralLogic(
      count,
      locale: localeName,
      other: '$count episodes',
      one: '1 episode',
    );
    return '$_temp0';
  }

  @override
  String hiddenEpisodeCount(int count) {
    String _temp0 = intl.Intl.pluralLogic(
      count,
      locale: localeName,
      other: '$count hidden',
      one: '1 hidden',
    );
    return '$_temp0';
  }

  @override
  String selectTitle(String title) {
    return 'Select $title';
  }

  @override
  String get selectAllShown => 'Select every title shown';

  @override
  String selectedCount(int count) {
    String _temp0 = intl.Intl.pluralLogic(
      count,
      locale: localeName,
      other: '$count selected',
      one: '1 selected',
    );
    return '$_temp0';
  }

  @override
  String get clearSelection => 'Clear selection';

  @override
  String get editTitle => 'Edit';

  @override
  String get changeVj => 'Change VJ';

  @override
  String get showAgain => 'Show again';

  @override
  String shownAgain(String title) {
    return '“$title” is showing again';
  }

  @override
  String get withdraw => 'Withdraw';

  @override
  String withdrawTitle(String title) {
    return 'Withdraw “$title”?';
  }

  @override
  String withdrawManyTitle(int count) {
    String _temp0 = intl.Intl.pluralLogic(
      count,
      locale: localeName,
      other: 'Withdraw $count titles?',
      one: 'Withdraw 1 title?',
    );
    return '$_temp0';
  }

  @override
  String get withdrawMessage =>
      'Viewers stop seeing it at once: it leaves every list, search and Continue watching. Nothing is deleted. It goes back to Drafts, and Show again brings it back. Copies viewers already downloaded are theirs, and can\'t be taken back.';

  @override
  String withdrawnNow(String title) {
    return '“$title” withdrawn to Drafts';
  }

  @override
  String hideManyTitle(int count) {
    String _temp0 = intl.Intl.pluralLogic(
      count,
      locale: localeName,
      other: 'Hide $count titles?',
      one: 'Hide 1 title?',
    );
    return '$_temp0';
  }

  @override
  String creditManyTitle(int count) {
    String _temp0 = intl.Intl.pluralLogic(
      count,
      locale: localeName,
      other: 'Credit $count titles to…',
      one: 'Credit 1 title to…',
    );
    return '$_temp0';
  }

  @override
  String get creditManyMessage =>
      'A wrong credit, published, harms a VJ. Check each title first.';

  @override
  String bulkChanged(int count) {
    String _temp0 = intl.Intl.pluralLogic(
      count,
      locale: localeName,
      other: '$count titles changed.',
      one: '1 title changed.',
      zero: 'Nothing changed.',
    );
    return '$_temp0';
  }

  @override
  String bulkSkipped(String list) {
    return 'Skipped:\n$list';
  }

  @override
  String get deletePublishedMessage =>
      'This can\'t be undone. It disappears for viewers at once, and its details and every video are deleted from VeloraUG and the server. Copies viewers already downloaded are theirs, and can\'t be taken back. To take it down for now instead, hide or withdraw it.';

  @override
  String get hiddenExplained =>
      'Hidden: viewers can\'t see it. Show again puts it back as it was.';

  @override
  String get withdrawnExplained =>
      'Withdrawn: back to a draft, once published. Show again publishes it again, in its old place among the newest.';

  @override
  String get viewerDetails => 'What viewers see';

  @override
  String get viewerDetailsIntro =>
      'This title\'s own details, shown over TMDB\'s or the typed-in ones. Leave one empty to show those instead. Other VJs\' editions of the same film keep theirs.';

  @override
  String get descriptionForViewers => 'Description';

  @override
  String get descriptionHelp =>
      'Empty: the description shown greyed out is used.';

  @override
  String get descriptionHelpNoSource => 'Up to 5,000 characters.';

  @override
  String get trailerAddress => 'Trailer, a YouTube address';

  @override
  String get trailerHelp => 'Empty: TMDB\'s trailer is used.';

  @override
  String get trailerHelpNoSource => 'Empty: no trailer is shown.';

  @override
  String get backdrop => 'Backdrop';

  @override
  String get backdropOwn => 'This title\'s own backdrop.';

  @override
  String get backdropFromSource =>
      'TMDB\'s backdrop. Upload one to use your own.';

  @override
  String get backdropNone => 'No backdrop. Upload one: 16 by 9, up to 2 MB.';

  @override
  String get uploadBackdrop => 'Upload a backdrop';

  @override
  String get useSourceBackdrop => 'Use TMDB\'s instead';

  @override
  String get backdropSaved => 'Backdrop saved';

  @override
  String get backdropRemoved => 'Back to TMDB\'s backdrop';

  @override
  String get saveDetails => 'Save details';

  @override
  String get detailsSaved => 'Details saved';

  @override
  String episodeActions(String episode) {
    return 'Actions for $episode';
  }

  @override
  String get editEpisode => 'Edit episode';

  @override
  String get editEpisodeHelp =>
      'A number another episode has swaps the two, to put them in order.';

  @override
  String get episodeSaved => 'Episode saved';

  @override
  String get hideEpisode => 'Hide episode';

  @override
  String get showEpisode => 'Show episode';

  @override
  String get episodeHidden => 'Episode hidden';

  @override
  String get episodeShown => 'Episode showing again';

  @override
  String get withdrawEpisode => 'Withdraw episode';

  @override
  String withdrawEpisodeTitle(String episode) {
    return 'Withdraw $episode?';
  }

  @override
  String get withdrawEpisodeMessage =>
      'Viewers stop seeing it, and it waits for approval in Drafts again. Nothing is deleted.';

  @override
  String get episodeWithdrawn => 'Episode withdrawn to Drafts';

  @override
  String deleteEpisodeTitle(String episode) {
    return 'Delete $episode?';
  }

  @override
  String get deleteEpisodeMessage =>
      'This can\'t be undone. The episode and its video are deleted from VeloraUG and the server. The rest of the series stays.';

  @override
  String get episodeDeleted => 'Episode deleted';

  @override
  String get searchVjs => 'Search VJs and their spellings';

  @override
  String vjCount(int count) {
    String _temp0 = intl.Intl.pluralLogic(
      count,
      locale: localeName,
      other: '$count VJs',
      one: '1 VJ',
      zero: 'No VJs match',
    );
    return '$_temp0';
  }

  @override
  String get vjActive => 'Active';

  @override
  String get vjInactive => 'Inactive';

  @override
  String get vjFeatured => 'Featured';

  @override
  String vjPlace(int place) {
    return 'Place $place';
  }

  @override
  String get sortName => 'Name';

  @override
  String get sortMostTitles => 'Most titles';

  @override
  String get sortAppOrder => 'As in the app';

  @override
  String hiddenTitleCount(int count) {
    String _temp0 = intl.Intl.pluralLogic(
      count,
      locale: localeName,
      other: '$count hidden',
      one: '1 hidden',
    );
    return '$_temp0';
  }

  @override
  String draftCount(int count) {
    String _temp0 = intl.Intl.pluralLogic(
      count,
      locale: localeName,
      other: '$count drafts',
      one: '1 draft',
    );
    return '$_temp0';
  }

  @override
  String get vjProfile => 'Profile';

  @override
  String get vjNoBioYet => 'No bio yet. Edit to add one.';

  @override
  String get vjNoLinks => 'No links yet.';

  @override
  String get website => 'Website';

  @override
  String get makeInactive => 'Make inactive';

  @override
  String get makeActive => 'Make active';

  @override
  String deactivateVjTitle(String name) {
    return 'Make $name inactive?';
  }

  @override
  String get deactivateVjMessage =>
      'They leave the app\'s VJ list, and their page can\'t be found. Their titles stay, still credited to them, and can still be watched. Make them active again at any time.';

  @override
  String vjActivated(String name) {
    return '$name is active';
  }

  @override
  String vjDeactivated(String name) {
    return '$name is inactive';
  }

  @override
  String get mergeVj => 'Merge into another VJ';

  @override
  String mergeVjTitle(String name) {
    return 'Merge $name into…';
  }

  @override
  String get mergeVjChoose =>
      'Choose the VJ who stays. This one\'s titles move to them.';

  @override
  String mergeVjConfirmTitle(String from, String into) {
    return 'Merge $from into $into?';
  }

  @override
  String mergeVjConfirmMessage(int count, String from, String into) {
    String _temp0 = intl.Intl.pluralLogic(
      count,
      locale: localeName,
      other: 'All $count of $from\'s titles move to $into.',
      one: '$from\'s 1 title moves to $into.',
      zero: '$from has no titles.',
    );
    return '$_temp0 $from is then deleted, and their name kept as one of $into\'s other spellings. This can\'t be undone.';
  }

  @override
  String vjMerged(int count, String name) {
    String _temp0 = intl.Intl.pluralLogic(
      count,
      locale: localeName,
      other: '$count titles moved to $name',
      one: '1 title moved to $name',
    );
    return '$_temp0';
  }

  @override
  String deleteVjTitle(String name) {
    return 'Delete $name?';
  }

  @override
  String get deleteVjMessage => 'They have no titles. This can\'t be undone.';

  @override
  String vjDeleted(String name) {
    return '$name deleted';
  }

  @override
  String vjTitles(int count) {
    String _temp0 = intl.Intl.pluralLogic(
      count,
      locale: localeName,
      other: '$count titles in the Library',
      one: '1 title in the Library',
      zero: 'Titles',
    );
    return '$_temp0';
  }

  @override
  String get vjNoTitles => 'Nothing published, hidden or withdrawn yet.';

  @override
  String vjDraftsElsewhere(int count) {
    String _temp0 = intl.Intl.pluralLogic(
      count,
      locale: localeName,
      other: 'And $count drafts, in Drafts.',
      one: 'And 1 draft, in Drafts.',
    );
    return '$_temp0';
  }

  @override
  String vjMoreInLibrary(int count) {
    return 'And $count more: filter the Library by this VJ.';
  }

  @override
  String get vjInTheApp => 'In the app';

  @override
  String get vjFeaturedHelp => 'Listed first among VJs.';

  @override
  String get vjPlaceLabel => 'Place in the list (optional)';

  @override
  String get vjPlaceHelp =>
      '1 comes first, after featured VJs. Empty: by name, after those with a place.';

  @override
  String get vjLinks => 'Links';

  @override
  String get linkMustBeHttps => 'Give the whole address, starting https://';

  @override
  String vjFollowOn(String name, String site) {
    return '$name on $site';
  }

  @override
  String adminSubscriptionsIntro(int minutes) {
    return 'Money, subscribers and every payment. A payment not paid within $minutes minutes is checked with Pesapal and, if still unpaid, shown as expired.';
  }

  @override
  String get metricRevenueToday => 'Taken today';

  @override
  String get metricRevenue7Days => 'Taken in 7 days';

  @override
  String get metricSuccessRate => 'Paid, of payments in 30 days';

  @override
  String get metricEndingSoon => 'Passes ending in 3 days';

  @override
  String get metricFreeDays => 'Free days given in 30 days';

  @override
  String subscribersByPlan(String list) {
    return 'Subscribers by plan: $list';
  }

  @override
  String get revenueChartTitle => 'Money taken each day, last 30 days';

  @override
  String get revenueChartEmpty => 'No figures yet.';

  @override
  String get revenueChartNone => 'Nothing taken in 30 days';

  @override
  String revenueChartDay(String day, String amount, int count) {
    String _temp0 = intl.Intl.pluralLogic(
      count,
      locale: localeName,
      other: '$count payments',
      one: '1 payment',
      zero: 'no payments',
    );
    return '$day: $amount, $_temp0';
  }

  @override
  String get showAsTable => 'Show as table';

  @override
  String get showAsChart => 'Show as chart';

  @override
  String paymentsCount(int count) {
    String _temp0 = intl.Intl.pluralLogic(
      count,
      locale: localeName,
      other: '$count payments',
      one: '1 payment',
      zero: 'No payments',
    );
    return '$_temp0';
  }

  @override
  String get searchPayments => 'Search payments';

  @override
  String get searchPaymentsHelp =>
      'Email, phone, account or payment ID, Pesapal tracking ID or confirmation code';

  @override
  String get paymentStateWaiting => 'Waiting';

  @override
  String get paymentStatePaid => 'Paid';

  @override
  String get paymentStateExpired => 'Expired';

  @override
  String get paymentPlanFilter => 'Plan';

  @override
  String get paymentDates => 'Any date';

  @override
  String paymentDatesChosen(String from, String to) {
    return '$from to $to';
  }

  @override
  String get clearDates => 'Any date';

  @override
  String get exportCsv => 'Export CSV';

  @override
  String paymentsExported(String name) {
    return 'Saved $name';
  }

  @override
  String get exportWebOnly => 'Exporting works in the browser only.';

  @override
  String get searchSubscribers => 'Search by email, phone or account ID';

  @override
  String get settingFreeDaysDevices => 'Devices with free days';

  @override
  String get settingFreeDaysDevicesHelp =>
      'Free days are for watching only, never downloading. How many devices can watch on them, 1 to 3. Applies to free days given from now on.';

  @override
  String get settingFreeDaysStreams => 'Streams at once with free days';

  @override
  String get settingFreeDaysStreamsHelp =>
      'How many of those devices can watch at the same time, 1 to 3.';

  @override
  String get freeDaysName => 'Free days';

  @override
  String get watchOnlyFact => 'Watch only: no downloads';

  @override
  String get watchOnlyMessage =>
      'Free days are for watching only. Choose a plan to download.';

  @override
  String get giftName => 'Gift';

  @override
  String get noticeGiftTitle => 'A gift for you';

  @override
  String get giftsTitle => 'Gifts';

  @override
  String get giftsNone => 'No gifts yet.';

  @override
  String get giftsCouldNotLoad => 'Couldn\'t load your gifts';

  @override
  String giftLine(int days, String plan) {
    String _temp0 = intl.Intl.pluralLogic(
      days,
      locale: localeName,
      other: '$days days',
      one: '1 day',
    );
    return '$_temp0 of $plan';
  }

  @override
  String get giftStateAvailable => 'Ready to redeem';

  @override
  String get giftStateRedeemed => 'Redeemed';

  @override
  String get giftStateExpired => 'Expired';

  @override
  String get giftStateWithdrawn => 'Withdrawn';

  @override
  String giftRedeemBy(String date) {
    return 'Redeem by $date';
  }

  @override
  String get giftWatchOnly =>
      'The days start when you redeem, after any plan you have now. For watching only, not downloading.';

  @override
  String get giftRedeem => 'Redeem';

  @override
  String get giftCode => 'Gift code';

  @override
  String get giftCodeHelp => 'Got a gift code by email? Enter it here.';

  @override
  String get giftCodeNeeded => 'Enter the code from your gift\'s email.';

  @override
  String get giftCodeWrong =>
      'That code isn\'t right, or isn\'t for this account. Check it, or redeem your gift above.';

  @override
  String giftRedeemed(String start, String end) {
    return 'Gift redeemed: watch from $start until $end.';
  }

  @override
  String get giftUsed => 'This gift has already been redeemed.';

  @override
  String get giftExpired => 'This gift\'s redeem-by date has passed.';

  @override
  String get giftWithdrawn => 'This gift was withdrawn.';

  @override
  String notificationGiftReceived(String plan) {
    return 'You\'ve been given a gift: $plan. Redeem it in Plans & membership.';
  }

  @override
  String get vouchersTitle => 'Gift vouchers';

  @override
  String get vouchersNone => 'No vouchers.';

  @override
  String get voucherIntro =>
      'Each account gets its own voucher, emailed with a code. The days start when they redeem it, after any plan they have, and are for watching only, on the device and stream limits in Settings.';

  @override
  String voucherGiftTo(int count) {
    String _temp0 = intl.Intl.pluralLogic(
      count,
      locale: localeName,
      other: 'Gift a voucher to $count accounts',
      one: 'Gift a voucher',
    );
    return '$_temp0';
  }

  @override
  String get voucherGiftOne => 'Gift a voucher';

  @override
  String get voucherRedeemWithin => 'Days to redeem it in, 1 to 365';

  @override
  String get voucherNote => 'Note for the email (optional)';

  @override
  String get voucherNoteHelp =>
      'Shown to the account holder, such as why it\'s given.';

  @override
  String get voucherSend => 'Make and email';

  @override
  String vouchersMade(int count) {
    String _temp0 = intl.Intl.pluralLogic(
      count,
      locale: localeName,
      other: '$count vouchers made. Their emails are on their way.',
      one: '1 voucher made. Its email is on its way.',
    );
    return '$_temp0';
  }

  @override
  String voucherMade(String date) {
    return 'Made $date';
  }

  @override
  String voucherRedeemedOn(String date) {
    return 'Redeemed $date';
  }

  @override
  String get voucherEmailSent => 'Email sent';

  @override
  String get voucherEmailFailedShort => 'Email failed, trying again';

  @override
  String get voucherEmailWaiting => 'Email waiting';

  @override
  String get voucherResend => 'Resend email';

  @override
  String get voucherResendTitle => 'Resend this voucher\'s email?';

  @override
  String get voucherResendMessage =>
      'It\'s sent with a new code. The code in any earlier email stops working.';

  @override
  String get voucherResent => 'Email sent again, with a new code.';

  @override
  String get voucherEmailFailed =>
      'The email couldn\'t be sent. It will be tried again.';

  @override
  String get voucherRevoke => 'Withdraw';

  @override
  String get voucherRevokeTitle => 'Withdraw this voucher?';

  @override
  String get voucherRevokeMessage =>
      'It can\'t be redeemed after this. This can\'t be undone.';

  @override
  String get voucherRevoked => 'Voucher withdrawn.';

  @override
  String get chooseForVoucher => 'Choose for a gift voucher';

  @override
  String get clearChosen => 'Clear choice';

  @override
  String get passGift => 'Gift voucher';

  @override
  String accountAccessGift(String date) {
    return 'Gift until $date';
  }

  @override
  String downloadAllowance(int used, int limit) {
    return '$used of $limit downloads of this title used on your plan: one on each device.';
  }

  @override
  String get downloadUsedMessage =>
      'You\'ve already downloaded this on this device with this plan. Renew or change plan to download it again.';

  @override
  String get downloadsFullMessage =>
      'This has been downloaded on every device your plan allows. Renew or change plan to download it again.';

  @override
  String get renewOrChangePlan => 'Renew or change plan';

  @override
  String get adminDownloadsOf => 'Downloads';

  @override
  String get adminDownloadsHelp =>
      'On a paid plan, each device downloads each title once, on as many devices as the plan allows. A new plan or renewal starts again. Reset one only for a support case, such as a lost file.';

  @override
  String get adminDownloadsNone => 'No downloads on a paid plan.';

  @override
  String get downloadStateDone => 'Downloaded';

  @override
  String get downloadStateRunning => 'Downloading';

  @override
  String get downloadStateReset => 'Reset by an admin';

  @override
  String get downloadStateLapsed => 'Not finished';

  @override
  String get resetDownload => 'Reset';

  @override
  String get resetDownloadTitle => 'Reset this download?';

  @override
  String resetDownloadMessage(String title, String device) {
    return '$device can download $title again on this plan.';
  }

  @override
  String get downloadResetDone => 'Download reset.';

  @override
  String get findAccounts => 'Find any account';

  @override
  String get findAccountsIntro =>
      'Every account, whether or not it has ever paid. Open one to give free days or see its devices.';

  @override
  String get searchAccounts => 'Search by email, name or account ID';

  @override
  String get accountsNone => 'No account matches.';

  @override
  String get showMoreAccounts => 'Show more';

  @override
  String accountAccessPaid(String plan, String date) {
    return '$plan until $date';
  }

  @override
  String accountAccessFree(String date) {
    return 'Free days until $date';
  }

  @override
  String get accountAccessNone => 'No plan';

  @override
  String accountResultLine(String access, int devices, String date) {
    String _temp0 = intl.Intl.pluralLogic(
      devices,
      locale: localeName,
      other: '$devices devices',
      one: '1 device',
    );
    return '$access · $_temp0 · joined $date';
  }

  @override
  String accountJoined(String date) {
    return 'Joined $date';
  }

  @override
  String get accountUnconfirmed => 'Email not confirmed';

  @override
  String get accountBanned => 'Banned';

  @override
  String get endingWithin3Days => 'Ending within 3 days';

  @override
  String get paymentContact => 'Contact';

  @override
  String get paymentMethod => 'Paid with';

  @override
  String get paymentConfirmationCode => 'Confirmation code';

  @override
  String get paymentTrackingId => 'Pesapal tracking ID';

  @override
  String get paymentId => 'Payment ID';

  @override
  String get paymentReason => 'Why';

  @override
  String get paymentTimeline => 'What happened';

  @override
  String get paymentTimeNotRecorded => 'time not recorded';

  @override
  String get stepStarted => 'Started in the app';

  @override
  String get stepSent => 'Sent to Pesapal';

  @override
  String get stepCompleted => 'Paid';

  @override
  String get stepFailed => 'Failed';

  @override
  String get stepExpired => 'Expired, not paid';

  @override
  String get stepReversed => 'Reversed by Pesapal';

  @override
  String get stepRefunded => 'Marked refunded';

  @override
  String paymentMadePass(String from, String to) {
    return 'Its pass: $from to $to';
  }

  @override
  String get paymentExpiredHelp =>
      'Not paid in time. If the viewer says they paid, re-check with Pesapal: a payment that went through is completed, with its pass.';

  @override
  String get recheckWithPesapal => 'Re-check with Pesapal';

  @override
  String paymentRechecked(String state) {
    return 'Pesapal checked: $state';
  }

  @override
  String get refundHowTo =>
      'Refunds are made on Pesapal\'s dashboard, which doesn\'t tell VeloraUG. Then mark it refunded here: its pass ends at once.';

  @override
  String get openAccount => 'Open account';

  @override
  String accountShort(String id) {
    return 'Account $id';
  }

  @override
  String accountIdLine(String id) {
    return 'Account ID $id';
  }

  @override
  String get adminPasses => 'Passes';

  @override
  String get passesNone => 'No passes.';

  @override
  String passFromTo(String from, String to) {
    return '$from to $to';
  }

  @override
  String get passBought => 'Bought';

  @override
  String get passGiven => 'Free days';

  @override
  String get passRunning => 'Running';

  @override
  String get passQueued => 'Still to come';

  @override
  String get passOver => 'Over';

  @override
  String get passEndedEarly => 'Ended early';

  @override
  String get revokePass => 'Revoke';

  @override
  String get revokePassTitle => 'Revoke this pass?';

  @override
  String revokePaidMessage(String plan) {
    return '$plan ends now and what it plays stops. Its downloads are reset and any pass after it starts now. The payment stays recorded: mark it refunded separately if the money goes back. This can\'t be undone.';
  }

  @override
  String revokeGivenMessage(String plan) {
    return '$plan ends now and what it plays stops. Any pass after it starts now. This can\'t be undone.';
  }

  @override
  String get passRevokedDone => 'Pass revoked.';

  @override
  String get freeDaysRevoked => 'Revoked';

  @override
  String get freeDaysTitle => 'Free days given';

  @override
  String get freeDaysNone => 'None.';

  @override
  String freeDaysLine(int days, String plan) {
    String _temp0 = intl.Intl.pluralLogic(
      days,
      locale: localeName,
      other: '$days days of $plan',
      one: '1 day of $plan',
    );
    return '$_temp0';
  }

  @override
  String givenBy(String email) {
    return 'by $email';
  }

  @override
  String get giveFreeDays => 'Give free days';

  @override
  String get giveFreeDaysIntro =>
      'They start when this account\'s passes end, or now if it has none: so they extend a pass, or start one. They are never counted as money. Free days are for watching only, never downloading, on the device and stream limits in Settings; the plan only names them.';

  @override
  String get freeDaysPlan => 'Plan';

  @override
  String get freeDaysCount => 'Days, 1 to 90';

  @override
  String get freeDaysReason => 'Why';

  @override
  String get freeDaysReasonHelp =>
      'Kept with the days, for other admins. Such as: sorry for Sunday\'s outage.';

  @override
  String freeDaysGiven(String from, String to) {
    return 'Free days given: $from to $to';
  }

  @override
  String get adminSettingsIntro =>
      'How VeloraUG runs. Changes to the first parts are saved together, with Save at the bottom.';

  @override
  String get settingsSupport => 'Support contacts';

  @override
  String get settingsMaintenance => 'Maintenance';

  @override
  String get settingsPayments => 'Payments';

  @override
  String get settingsViewers => 'Viewers';

  @override
  String get settingsContent => 'Content defaults';

  @override
  String get settingsPlans => 'Plans and pricing';

  @override
  String get settingsAbout => 'About';

  @override
  String get settingsUnsaved => 'Not saved';

  @override
  String get settingsUndo => 'Undo changes';

  @override
  String get settingsUseDefaults => 'Use defaults';

  @override
  String get settingsSave => 'Save';

  @override
  String get settingsDiscard => 'Discard';

  @override
  String settingsUnsavedParts(int count) {
    String _temp0 = intl.Intl.pluralLogic(
      count,
      locale: localeName,
      other: 'Changes in $count parts aren\'t saved',
      one: 'Changes in 1 part aren\'t saved',
    );
    return '$_temp0';
  }

  @override
  String settingsSaved(int count) {
    String _temp0 = intl.Intl.pluralLogic(
      count,
      locale: localeName,
      other: '$count settings saved',
      one: '1 setting saved',
    );
    return '$_temp0';
  }

  @override
  String get settingsFixFirst =>
      'Some settings need fixing first: see the red notes.';

  @override
  String get settingsSupportIntro =>
      'Shown to viewers under Settings, Help and support. Leave one empty to leave it out.';

  @override
  String get settingSupportEmail => 'Support email';

  @override
  String get settingSupportPhone => 'Support phone';

  @override
  String get settingSupportWhatsapp => 'Support WhatsApp';

  @override
  String get settingPhoneInvalid => 'Give the whole number, starting +256';

  @override
  String get settingMaintenance => 'Maintenance mode';

  @override
  String get settingMaintenanceHelp =>
      'Viewers see a notice at the top of the app, and can\'t buy passes. Watching and downloads carry on.';

  @override
  String get settingMaintenanceMessage => 'Message for viewers';

  @override
  String get settingMaintenanceMessageHelp =>
      'Such as: We\'re upgrading VeloraUG. Back by 6pm. Empty: a general notice.';

  @override
  String get settingMaintenancePreview => 'What viewers will see';

  @override
  String get maintenanceTitle => 'VeloraUG is being worked on';

  @override
  String get maintenanceDefault =>
      'Some things may not work for a while, and passes can\'t be bought until it\'s done.';

  @override
  String get settingProvider => 'Payment provider';

  @override
  String settingPesapalMode(String mode) {
    return 'Pesapal, $mode';
  }

  @override
  String get settingLive => 'live';

  @override
  String get settingSandbox => 'sandbox, for testing';

  @override
  String get settingNotSetUp => 'Not set up';

  @override
  String get settingProviderHelp =>
      'Pesapal\'s keys and mode are set on the server, where they stay secret.';

  @override
  String get settingTimeout => 'Give up on unpaid payments after, in minutes';

  @override
  String settingTimeoutHelp(int minutes) {
    return '5 to 1,440. Empty: the server\'s $minutes. Pesapal is asked first, and a payment paid later is still honoured.';
  }

  @override
  String get settingReminderDays =>
      'Remind viewers before their pass ends, in days';

  @override
  String get settingReminderDaysHelp =>
      '1 to 14. Viewers get a notification that many days before.';

  @override
  String get settingDefaultLanguage => 'Language of new drafts';

  @override
  String get settingDefaultLanguageHelp =>
      'Chosen at first in New draft and for uploads. Add languages below.';

  @override
  String get settingVideoLimit => 'Largest video';

  @override
  String settingVideoLimitValue(int size) {
    return '$size GB a file';
  }

  @override
  String get settingImageLimit => 'Largest poster or photo';

  @override
  String settingImageLimitValue(int size) {
    return '$size MB';
  }

  @override
  String get settingQualities => 'Qualities made';

  @override
  String get settingServerFixedHelp =>
      'These are set by the upload server and the media worker. Each video gets the qualities its original can fill.';

  @override
  String get settingPlansHelp =>
      'Plans, prices and which is featured are set under Subscriptions, beside their payments.';

  @override
  String get openSubscriptions => 'Open Subscriptions';

  @override
  String get adminRolesNote =>
      'Every admin can do everything. Roles with fewer rights aren\'t set up yet.';

  @override
  String get aboutEnvironment => 'Server';

  @override
  String get aboutApiVersion => 'API version';

  @override
  String get aboutSchemaVersion => 'Database migration';

  @override
  String get aboutUnknown => 'Unknown';

  @override
  String get aboutTmdb2 => 'TMDB details';

  @override
  String get aboutPlayback => 'Playback';

  @override
  String get aboutOn => 'On';

  @override
  String get aboutOff => 'Not set up';

  @override
  String get supportGroup => 'Help and support';

  @override
  String get supportWhatsapp => 'Chat on WhatsApp';

  @override
  String get supportCall => 'Call us';

  @override
  String get supportEmail => 'Email us';

  @override
  String get ageRatingAll => 'All ages';

  @override
  String ageRatingAndOver(String age) {
    return '$age+';
  }

  @override
  String get ageRatingAllSemantics => 'Suitable for all ages';

  @override
  String ageRatingSemantics(String age) {
    return 'For ages $age and over';
  }

  @override
  String get ageRatingField => 'Age rating (optional)';

  @override
  String get ageRatingNotSet => 'Not set';

  @override
  String get ageRatingHelp =>
      'Who the title suits. Set by you, not TMDB. Every VJ\'s version of this title shares it.';

  @override
  String get ageRatingNeedsDetails =>
      'Choose or type the details first to set an age rating.';

  @override
  String get trailerOptional => 'Trailer, a YouTube address (optional)';

  @override
  String get chooseBackdrop => 'Choose a backdrop (optional)';

  @override
  String get backdropChosen => 'Backdrop chosen. It is uploaded when you save.';

  @override
  String get detailsMissingFromTmdb => 'Details missing from TMDB';

  @override
  String get reuseTitleDetails => 'Use details from a published title';

  @override
  String get reuseSearchHelpMovie =>
      'Search published movies by title. Try it without its part number.';

  @override
  String get reuseSearchHelpSeries =>
      'Search published series by title. Try it without its season number.';

  @override
  String get reuseNoResults => 'No published titles match that.';

  @override
  String reuseFirstEpisode(int season, int episode, String date) {
    return 'S$season E$episode published $date';
  }

  @override
  String get reuseShared =>
      'Its details, poster and backdrop are shared, not uploaded again. Also copy its own:';

  @override
  String get reuseCopyDescription => 'Description';

  @override
  String get reuseItHasNone => 'It has none';

  @override
  String get reuseReplace => 'Replace what this title already has';

  @override
  String get reuseReplaceHelp =>
      'Off: only what this title is missing is filled in.';

  @override
  String get reuseUse => 'Use these details';

  @override
  String get detailsSamePublished => 'Same as a published title';

  @override
  String get detailsSamePublishedHelp =>
      'Share a published title\'s details, poster and backdrop. Nothing is typed or uploaded again.';

  @override
  String get choosePublishedTitle => 'Choose a published title';

  @override
  String get changePublishedTitle => 'Choose another';

  @override
  String get reuseChooseFirst =>
      'Choose the published title to share details with, or pick another way.';

  @override
  String sharedDetailsNote(int count) {
    String _temp0 = intl.Intl.pluralLogic(
      count,
      locale: localeName,
      other: '$count other titles share these details.',
      one: '1 other title shares these details.',
    );
    return '$_temp0';
  }

  @override
  String get sharedDetailsTitle => 'These details are shared';

  @override
  String sharedDetailsMessage(int count) {
    String _temp0 = intl.Intl.pluralLogic(
      count,
      locale: localeName,
      other: '$count other titles use these details.',
      one: '1 other title uses these details.',
    );
    return '$_temp0 Change the age rating for all of them, or give this title its own copy first? Its own copy no longer follows TMDB, nor shows TMDB\'s rating.';
  }

  @override
  String get sharedChangeAll => 'Change for all';

  @override
  String get sharedOwnCopy => 'Own copy for this title';

  @override
  String uploadServerWaiting(String reason, int minutes) {
    return '$reason Trying again in $minutes min.';
  }

  @override
  String uploadServerWaitingNoReason(int minutes) {
    return 'The server can\'t take this upload yet. Trying again in $minutes min.';
  }

  @override
  String get adminStorage => 'Storage';

  @override
  String get storageIntro =>
      'The media disk, the conversion queue, alerts and cleanup, from the server\'s own reports. It refreshes every 15 seconds.';

  @override
  String storageUpdated(String time) {
    return 'Updated $time';
  }

  @override
  String get storageHealth => 'Health';

  @override
  String get storageWorkerOk => 'Worker reporting';

  @override
  String get storageWorkerSilent => 'Worker silent';

  @override
  String storageWorkerSilentFor(int minutes) {
    return 'The media worker last reported $minutes min ago. Nothing converts or publishes while it\'s silent.';
  }

  @override
  String get storageNoReport => 'The media worker hasn\'t reported yet.';

  @override
  String get storageUploadsOpen => 'Uploads open';

  @override
  String get storageUploadsPaused => 'Uploads paused';

  @override
  String storagePausedBecause(String reason) {
    return 'Paused: $reason';
  }

  @override
  String get storagePause => 'Pause uploads';

  @override
  String get storageResume => 'Resume uploads';

  @override
  String get storagePauseTitle => 'Pause new uploads?';

  @override
  String get storagePauseMessage =>
      'Uploads already started carry on. New ones wait, and try again by themselves, until uploads are resumed. Say why, for other admins.';

  @override
  String get storagePauseReason => 'Why uploads are paused';

  @override
  String get storagePaused => 'New uploads paused';

  @override
  String get storageResumeTitle => 'Resume uploads?';

  @override
  String get storageResumeMessage =>
      'New uploads start again, as long as the server has room for them.';

  @override
  String get storageResumed => 'Uploads resumed';

  @override
  String get storageDisk => 'Media disk';

  @override
  String storageUsedOf(String used, String total, String percent) {
    return '$used of $total used, $percent%';
  }

  @override
  String storageFree(String free) {
    return '$free free';
  }

  @override
  String storageOwed(int count, String bytes) {
    String _temp0 = intl.Intl.pluralLogic(
      count,
      locale: localeName,
      other: '$count uploads in progress still have $bytes to send',
      one: '1 upload in progress still has $bytes to send',
      zero: 'No uploads in progress',
    );
    return '$_temp0';
  }

  @override
  String storageStale(int count, String bytes) {
    String _temp0 = intl.Intl.pluralLogic(
      count,
      locale: localeName,
      other: '$count uploads idle for over a day ($bytes unsent)',
      one: '1 upload idle for over a day ($bytes unsent)',
    );
    return '$_temp0';
  }

  @override
  String get storageTrend => 'Last 7 days';

  @override
  String storageTrendSummary(String from, String to) {
    return 'Disk use went from $from% to $to% over the last 7 days';
  }

  @override
  String get storageQueue => 'Queue';

  @override
  String get storageQueueEmpty => 'Nothing is waiting or converting.';

  @override
  String storageOldestWaiting(String age) {
    return 'Oldest waiting to convert: $age';
  }

  @override
  String storageDeferred(int count) {
    String _temp0 = intl.Intl.pluralLogic(
      count,
      locale: localeName,
      other: '$count waiting to try again',
      one: '1 waiting to try again',
    );
    return '$_temp0';
  }

  @override
  String storageReady24h(int count) {
    String _temp0 = intl.Intl.pluralLogic(
      count,
      locale: localeName,
      other: '$count ready in the last 24 hours',
      one: '1 ready in the last 24 hours',
      zero: 'None ready in the last 24 hours',
    );
    return '$_temp0';
  }

  @override
  String get storageFailures => 'Why videos wait or failed';

  @override
  String storageHours(int hours) {
    return '$hours h';
  }

  @override
  String storageMinutes(int minutes) {
    return '$minutes min';
  }

  @override
  String get storageAlerts => 'Alerts';

  @override
  String get storageNoAlerts =>
      'No alerts. Storage and conversions look healthy.';

  @override
  String get storageCritical => 'Critical';

  @override
  String get storageWarning => 'Warning';

  @override
  String storageSince(String time) {
    return 'Since $time';
  }

  @override
  String get storageVideos => 'Videos';

  @override
  String get storageFilterUnfinished => 'Not finished';

  @override
  String get storageNoVideos => 'No videos here.';

  @override
  String storageShowMore(int count) {
    return 'Show more ($count left)';
  }

  @override
  String storageEpisodeTitle(String title, int season, int episode) {
    return '$title, S$season E$episode';
  }

  @override
  String storageQueuePlace(int place) {
    return 'Number $place in the queue';
  }

  @override
  String storageAttempts(int count) {
    String _temp0 = intl.Intl.pluralLogic(
      count,
      locale: localeName,
      other: '$count failed attempts',
      one: '1 failed attempt',
    );
    return '$_temp0';
  }

  @override
  String storageTriesAgain(String time) {
    return 'Tries again at $time';
  }

  @override
  String storageProgress(int percent) {
    return '$percent% done';
  }

  @override
  String get storageRetry => 'Retry';

  @override
  String get storageRetryTitle => 'Convert this video again?';

  @override
  String storageRetryMessage(String title) {
    return '$title goes back in the queue and is converted again from its upload.';
  }

  @override
  String get storageRetried => 'Back in the queue';

  @override
  String get storageDiscard => 'Discard';

  @override
  String get storageDiscardTitle => 'Discard this video?';

  @override
  String storageDiscardMessage(String title) {
    return 'The upload of $title is deleted from the server. Its draft stays, ready for a new upload. This can\'t be undone.';
  }

  @override
  String get storageDiscarded =>
      'Discarded. The server deletes its upload shortly.';

  @override
  String get storageStateUploading => 'Uploading';

  @override
  String get storageStateWaiting => 'Waiting';

  @override
  String get storageStateChecking => 'Checking';

  @override
  String get storageStateConverting => 'Converting';

  @override
  String get storageStatePublishing => 'Publishing';

  @override
  String get storageStateRemoving => 'Removing';

  @override
  String get storageStateFailed => 'Failed';

  @override
  String get storageStateReady => 'Ready';

  @override
  String get storageStateRefused => 'Refused';

  @override
  String get storageStateRemoved => 'Removed';

  @override
  String get failureStorage => 'Waiting for disk space';

  @override
  String get failureOutputLimit => 'The conversion grew too large';

  @override
  String get failureTimeout => 'Took too long';

  @override
  String get failureConversion => 'The video couldn\'t be converted';

  @override
  String get failureConverter => 'The converter wasn\'t answering';

  @override
  String get failureWorker => 'An error on the server';

  @override
  String get failureMissing => 'The upload is missing';

  @override
  String get failurePublish => 'Publishing to storage failed';

  @override
  String get failureRemove => 'Removing it failed';

  @override
  String get storageCleanup => 'Cleanup';

  @override
  String storageCleanupIntro(String time) {
    return 'What the server could delete, from its check at $time. Only what the database says is safe can be chosen here. The rest is for the server\'s runbook.';
  }

  @override
  String get storageCleanupNoPreview =>
      'The server hasn\'t checked its files yet.';

  @override
  String storageEntries(int count, String bytes) {
    String _temp0 = intl.Intl.pluralLogic(
      count,
      locale: localeName,
      other: '$count items, $bytes',
      one: '1 item, $bytes',
    );
    return '$_temp0';
  }

  @override
  String get storageNeedsReview => 'for review on the server';

  @override
  String get storageKept => 'kept';

  @override
  String get storageCleanupAction => 'Delete selected';

  @override
  String get storageCleanupTitle => 'Delete these files from the server?';

  @override
  String storageCleanupMessage(String bytes) {
    return 'About $bytes is deleted by the media worker, after it checks each file again. It runs only if cleanup is enabled on the server. This can\'t be undone.';
  }

  @override
  String get storageCleanupRequested =>
      'Cleanup asked for. The server does it within a minute.';

  @override
  String get storageCleanupWaiting => 'A cleanup is waiting or running.';

  @override
  String get storageRecentCleanups => 'Recent cleanups';

  @override
  String storageFreed(String bytes) {
    return '$bytes freed';
  }

  @override
  String get requestPending => 'Waiting';

  @override
  String get requestRunning => 'Running';

  @override
  String get requestDone => 'Done';

  @override
  String get requestRefused => 'Refused';

  @override
  String get requestFailed => 'Failed';

  @override
  String get cleanupPublished => 'Copies of published videos';

  @override
  String get cleanupRemoved => 'Copies of deleted videos';

  @override
  String get cleanupRefused => 'Refused uploads';

  @override
  String get cleanupWorkspace => 'Leftover conversion work';

  @override
  String get cleanupExpired => 'Uploads past their resume window';

  @override
  String get cleanupQuarantineExpired => 'Quarantined over 72 hours';

  @override
  String get cleanupOrphan => 'Files with no record';

  @override
  String get cleanupUnknown => 'Unknown files';

  @override
  String get cleanupAbandoned => 'Uploads idle for over a day';

  @override
  String get cleanupFailedKept => 'Failed videos kept over a week';

  @override
  String get cleanupQuarantined => 'In quarantine';

  @override
  String get cleanupActive => 'Uploads in progress';

  @override
  String get cleanupFailedSource => 'Failed videos\' uploads';

  @override
  String get cleanupInUse => 'In use';

  @override
  String get cleanupLink => 'Links (never touched)';
}
